from __future__ import annotations

import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.webscraper import classify_page, dedupe_sites, canonical_site, _is_transient_driver_error  # noqa: E402


class _FakeTTY(io.StringIO):
    def isatty(self):
        return True


def page(title="", final="", main="", body="", source=""):
    return {"title": title, "final": final, "main": main, "body": body, "source": source or body}


USER = "olegi0001"
CTRL = "zqx9k7m2w4p8t3v6"


class ClassifyTests(unittest.TestCase):
    def test_profile_found(self):
        u = page(title="olegi0001 (Oleg) - Profile", final=f"https://example.com/{USER}",
                 main=f"{USER} Oleg Developer of things. 42 followers. Joined 2020. Lots of public activity here.")
        c = page(title="Profile not found", final=f"https://example.com/{CTRL}",
                 main="We could not find that profile. Try searching for someone else on this site today.")
        self.assertEqual(classify_page(u, c, "no such user", USER, CTRL), "found")

    def test_soft404_same_shell_not_found(self):
        base = ("Sorry, that page does not exist. Go home or search the site. " * 8)
        u = page(title=f"{USER} - Profile", final=f"https://example.com/{USER}", main=base)
        c = page(title=f"{CTRL} - Profile", final=f"https://example.com/{CTRL}", main=base)
        self.assertEqual(classify_page(u, c, "no such user", USER, CTRL), "not_found")

    def test_error_phrase_in_main_not_found(self):
        u = page(title="Page not found", final=f"https://gumroad.com/{USER}",
                 main="Page not found. The thing you were looking for doesn't exist. Go home?")
        c = page(title="Page not found", final=f"https://gumroad.com/{CTRL}",
                 main="Page not found. The thing you were looking for doesn't exist. Go home?")
        self.assertEqual(classify_page(u, c, "Uh oh. Page not found", USER, CTRL), "not_found")

    def test_cloudflare_blocked_unknown(self):
        u = page(title="Just a moment...", final=f"https://codepen.io/{USER}",
                 main="example.com Performing security verification. This website uses a security service to protect against malicious bots.")
        c = page(title="Just a moment...", final=f"https://codepen.io/{CTRL}",
                 main="example.com Performing security verification. This website uses a security service to protect against malicious bots.")
        self.assertEqual(classify_page(u, c, "none", USER, CTRL), "unknown")

    def test_redirect_away_not_found(self):
        u = page(title="Home", final="https://example.com/",
                 main="Welcome to example. Sign up free today and discover people near you right now.")
        c = page(title="Home", final="https://example.com/",
                 main="Welcome to example. Sign up free today and discover people near you right now.")
        self.assertEqual(classify_page(u, c, "no such user", USER, CTRL), "not_found")

    def test_login_wall_same_as_control_not_found(self):
        base = "Log in to continue. Email or phone. Password. Forgotten account. " * 6
        u = page(title="Login", final=f"https://example.com/login?next=/{USER}", main=base)
        c = page(title="Login", final=f"https://example.com/login?next=/{CTRL}", main=base)
        self.assertEqual(classify_page(u, c, "no such user", USER, CTRL), "not_found")

    def test_none_error_message_never_matches_literal(self):
        # "none" appears in the CSS of almost every page; it must be ignored.
        u = page(title="Profile", final=f"https://example.com/{USER}",
                 main=f"{USER} Profile page with display none styling and lots of real content about this person here now.")
        c = page(title="Gone", final=f"https://example.com/{CTRL}",
                 main="This profile has been removed from the service. Nothing to see here at all today.")
        self.assertEqual(classify_page(u, c, "none", USER, CTRL), "found")

    def test_missing_control_with_heading_is_unknown(self):
        # A heading carrying the nick is not enough without a control page:
        # error templates are built from the slug. Found requires control.
        u = page(title=f"{USER} - Profile", final=f"https://example.com/{USER}",
                 main=f"{USER} public profile content that is genuinely different from any error page.")
        self.assertEqual(classify_page(u, None, "no such user", USER, CTRL), "unknown")

    def test_missing_control_without_evidence_unknown(self):
        u = page(title="Loading", final=f"https://example.com/{USER}", main="Please wait while we load the page for you.")
        self.assertEqual(classify_page(u, None, "no such user", USER, CTRL), "unknown")

    def test_long_shared_banner_prefix_not_found(self):
        banner = ("cookies and advertising choices this site uses personal data collected on our services, "
                  "such as page visits, through cookies and other device identifiers to generate personalized "
                  "content, remember preferences, analyze usage to improve products, and measure effectiveness. ") * 4
        err = "Sorry, that content is unavailable. Browse channels."
        u = page(title=f"{USER} - Twitch", final=f"https://www.twitch.tv/{USER}", main=banner + err)
        c = page(title=f"{CTRL} - Twitch", final=f"https://www.twitch.tv/{CTRL}", main=banner + "Browse Log In Sign Up " + err + " Recommended channels list here.")
        self.assertEqual(classify_page(u, c, "Sorry, that content is unavailable.", USER, CTRL), "not_found")

    def test_shared_error_sentence_despite_banner_variance(self):
        err = "Sorry. Unless you\u2019ve got a time machine, that content is unavailable."
        banner = ("cookies and advertising choices this site uses personal data collected on our services "
                  "such as page visits through cookies to generate personalized content and remember preferences. ") * 3
        u = page(title=f"{USER} - Twitch", final=f"https://www.twitch.tv/{USER}", main=banner + err + " Browse channels")
        c = page(title=f"{CTRL} - Twitch", final=f"https://www.twitch.tv/{CTRL}", main=err + " Browse channels")
        self.assertEqual(classify_page(u, c, err, USER, CTRL), "not_found")

    def test_title_slug_alone_without_control_is_unknown(self):
        # Error pages built from the URL slug put the nick in the title and
        # first block. Without a control page that must never read as found.
        u = page(title=f"{USER} - Twitch", final=f"https://www.twitch.tv/{USER}",
                 main=f"cookies banner text and then {USER} sorry that content is unavailable here")
        self.assertEqual(classify_page(u, None, "Sorry, that content is unavailable.", USER, CTRL), "unknown")

    def test_identical_site_title_is_not_found(self):
        # Generic shell (home/search) served for both nicks: same title.
        shell = "Welcome to the archive. Search the history of the web. " * 6
        u = page(title="Internet Archive: Digital Library", final=f"https://archive.org/details/@{USER}", main=shell)
        c = page(title="Internet Archive: Digital Library", final=f"https://archive.org/details/@{CTRL}", main=shell)
        self.assertEqual(classify_page(u, c, "cannot find account", USER, CTRL), "not_found")

    def test_rotated_chrome_at_sim_0825_is_unknown_not_found(self):
        # Same error shell, banner rotated between fetches (Twitch measured
        # sim 0.825). Must not read as found; without decisive evidence it
        # lands in unknown rather than a false found.
        banner = "cookies and advertising choices we use personal data to personalize content. " * 12
        err = "Sorry. Unless you've got a time machine, that content is unavailable."
        u = page(title=f"{USER} - Twitch", final=f"https://www.twitch.tv/{USER}", main=banner + err + " Browse channels")
        c = page(title=f"{CTRL} - Twitch", final=f"https://www.twitch.tv/{CTRL}", main=banner[:500] + "Browse Log In Sign Up " + err + " Recommended channels and more navigation links here.")
        self.assertNotEqual(classify_page(u, c, err, USER, CTRL), "found")

    def test_curly_apostrophe_phrase_matches_straight(self):
        u_page = page(title="Gone", final=f"https://example.com/{USER}", main="This account doesn\u2019t exist here anymore.")
        c_page = page(title="Gone", final=f"https://example.com/{CTRL}", main="This account doesn\u2019t exist here anymore.")
        self.assertEqual(classify_page(u_page, c_page, "This account doesn\u2019t exist", USER, CTRL), "not_found")

    def test_404_title_with_empty_body_is_not_found(self):
        # LottieFiles: title says 404, body empty (JS not rendered).
        u = page(title="404 - Page Not Found | LottieFiles", final=f"https://lottiefiles.com/{USER}", main="", body="")
        self.assertEqual(classify_page(u, None, "We couldn't find the page you're looking for.", USER, CTRL), "not_found")

    def test_nick_substring_in_title_is_not_profile_evidence(self):
        # Nick "ann" is a substring of "Announcements": must not read found.
        chrome_pre = "search products community markets brokers more "
        chrome_suf = " shared footer navigation links " * 40
        u = page(title="Announcements - Site", final="https://example.com/ann",
                 main=chrome_pre + "ann new release notes and upcoming maintenance schedule for this week" + chrome_suf)
        c = page(title="Page not found - Site", final="https://example.com/zqx9k7m2w4p8t3v6",
                 main=chrome_pre + "unknown coordinates sorry that page could not be located" + chrome_suf)
        self.assertNotEqual(classify_page(u, c, "none", "ann", CTRL), "found")

    def test_login_wall_with_nick_in_title_is_not_found(self):
        chrome_pre = "members area site navigation "
        chrome_suf = " shared footer navigation links " * 40
        u = page(title=f"Log in to continue - {USER}", final=f"https://example.com/login?next=/{USER}",
                 main=chrome_pre + f"sign in to access the account page for {USER} enter your email and password" + chrome_suf)
        c = page(title="Page not found - Site", final=f"https://example.com/{CTRL}",
                 main=chrome_pre + "the page you requested was not found on this server" + chrome_suf)
        self.assertNotEqual(classify_page(u, c, "none", USER, CTRL), "found")

    def test_russian_not_found_title_with_nick_is_not_found(self):
        u = page(title=f"{USER} - Страница не найдена", final=f"https://example.ru/{USER}", main="")
        self.assertEqual(classify_page(u, None, "none", USER, CTRL), "not_found")

    def test_bitbucket_resource_not_found_with_cookie_banner_not_found(self):
        # Bitbucket: title 404, user page lacks the cookie banner while the
        # control page includes it; the shared "resource not found" text is
        # still the site's 404 page, not a profile.
        u = page(title="404 — Bitbucket", final=f"https://bitbucket.org/{USER}/",
                 main=f"resource not found return to the previous page or go back to your dashboard. log in")
        banner = ("atlassian uses cookies to improve your browsing experience, perform analytics and research, "
                  "and conduct advertising. accept all cookies to indicate that you agree to our use of cookies ")
        c = page(title="404 — Bitbucket", final=f"https://bitbucket.org/{CTRL}/",
                 main=banner + "resource not found return to the previous page or go back to your dashboard. log in")
        self.assertEqual(classify_page(u, c, "none", USER, CTRL), "not_found")

    def test_giphy_no_gifs_found_template_not_found(self):
        # Giphy redirects an unknown username to /explore/<nick> and renders
        # "no gifs found for <nick>" with rotating trending chips.
        u = page(title="GIFs - Find & Share on GIPHY", final=f"https://giphy.com/explore/{USER}",
                 main=f"domo kun sietey yuto explore {USER} gifs gifs stickers clips no gifs found for {USER}. try searching for stickers instead?")
        c = page(title="GIFs - Find & Share on GIPHY", final=f"https://giphy.com/explore/{CTRL}",
                 main=f"uefa euro argentinaflag explore {CTRL} gifs gifs stickers clips no gifs found for {CTRL}. try searching for stickers instead?")
        self.assertEqual(classify_page(u, c, "Oops! There's nothing here.", USER, CTRL), "not_found")

    def test_static_generic_title_real_profile_found(self):
        # Site uses one static title for every page; the body carries the
        # profile. Title equality alone must not hide the profile.
        u = page(title="My Site", final=f"https://example.com/{USER}",
                 main=f"{USER} profile page with real activity and followers joined 2020. " * 4)
        c = page(title="My Site", final=f"https://example.com/{CTRL}",
                 main="Sorry, this account does not exist. Go back to the home page and search. " * 4)
        self.assertEqual(classify_page(u, c, "none", USER, CTRL), "found")

    def test_profile_behind_shared_chrome_found(self):
        # TradingView pattern: huge shared nav/footer makes raw similarity
        # 0.93, but the title differs and the page-specific middle is
        # different ("joined oct 30, 2020" vs "unknown coordinates").
        chrome_pre = "search products community markets brokers more en get started "
        chrome_suf = (" made by humans english select market data provided by ice data services "
                      "select reference data provided by factset copyright 2026 factset research") * 6
        u = page(title=f"{USER} - Trading Ideas and Scripts - TradingView", final=f"https://www.tradingview.com/u/{USER}/",
                 main=chrome_pre + f"{USER} last seen followers 0 following 0 ideas 0 scripts 0 follow joined oct 30, 2020 ideas minds scripts no published ideas here yet see community ideas" + chrome_suf)
        c = page(title="Page not found - TradingView", final=f"https://www.tradingview.com/u/{CTRL}/",
                 main=chrome_pre + "unknown coordinates could you have found the void let us chart a safer course for home set course for home" + chrome_suf)
        self.assertEqual(classify_page(u, c, "https://www.tnaflix.com/profile/bad-data", USER, CTRL), "found")

    def test_instagram_shared_footer_found(self):
        footer = (" afrikaans العربية čeština dansk deutsch ελληνικά english español فارسی suomi français "
                  "עברית bahasa indonesia italiano 日本語 한국어 bahasa melayu norsk nederlands polski") * 8
        u = page(title="Ivanov Oleg (@olegi0001) • Instagram photos and videos", final=f"https://www.instagram.com/{USER}",
                 main=f"log in sign up {USER} 1 follower 0 following ivanov oleg meta about blog jobs help api privacy terms" + footer)
        c = page(title="Profile isn't available • Instagram", final=f"https://www.instagram.com/{CTRL}",
                 main="log in profile isn't available the link may be broken or the profile may have been removed sign up for instagram" + footer)
        self.assertEqual(classify_page(u, c, "Sorry, this page isn't available.", USER, CTRL), "found")

    def test_variable_nick_length_json_template_not_found(self):
        # Mojang-style JSON error: after a fixed mask both answers are the
        # same template even though the nick lengths differ.
        u = page(title="", final=f"https://api.mojang.com/users/profiles/minecraft/{USER}",
                 main=f'{{ "path" : "/users/profiles/minecraft/{USER}", "errormessage" : "couldn\'t find any profile with name {USER}" }}')
        c = page(title="", final=f"https://api.mojang.com/users/profiles/minecraft/{CTRL}",
                 main=f'{{ "path" : "/users/profiles/minecraft/{CTRL}", "errormessage" : "couldn\'t find any profile with name {CTRL}" }}')
        self.assertEqual(classify_page(u, c, "Not Found", USER, CTRL), "not_found")

    def test_not_found_title_blocks_shared_chrome_found(self):
        chrome_pre = "search products community markets brokers more "
        chrome_suf = " shared footer navigation links " * 30
        u = page(title=f"{USER} - Page not found - Site", final=f"https://example.com/{USER}",
                 main=chrome_pre + f"{USER} sorry the page you requested could not be located anywhere on this site today" + chrome_suf)
        c = page(title="Not found - Site", final=f"https://example.com/{CTRL}",
                 main=chrome_pre + "user not found try searching for another person on this site instead" + chrome_suf)
        self.assertEqual(classify_page(u, c, "none", USER, CTRL), "not_found")

    def test_chrome_error_unknown(self):
        u = page(title="example.com", final=f"https://example.com/{USER}", main="This site can't be reached", source="ERR_NAME_NOT_RESOLVED")
        self.assertEqual(classify_page(u, None, "no such user", USER, CTRL), "unknown")

    def test_transient_driver_error_markers(self):
        self.assertTrue(_is_transient_driver_error("unknown error: net::ERR_INTERNET_DISCONNECTED"))
        self.assertTrue(_is_transient_driver_error("chrome not reachable"))
        self.assertFalse(_is_transient_driver_error("net::ERR_NAME_NOT_RESOLVED"))

    def test_qrator_403_blocked_unknown(self):
        u = page(
            title="HTTP 403",
            final=f"https://www.babyblog.ru/user/{USER}",
            main="403 Error Forbidden Доступ к сайту www.babyblog.ru запрещен. Попробуйте зайти позже.",
        )
        self.assertEqual(classify_page(u, None, "none", USER, CTRL), "unknown")

    def test_osta_seller_query_found(self):
        # Osta seller pages put the nick in the query string, not in the path.
        u = page(
            title="Osta.ee - oksjonid, e-poed ja Eesti Disain - rohkelt eripakkumisi - Osta.ee",
            final="https://www.osta.ee/?fuseaction=listing.seller&q[seller]=BaronduVallon",
            main=("Kõik kategooriad (1) Auto/moto (1) Filtrid OTSI Kõik esemed Järjesta "
                  "1 tulemust 18\" CMS veljed + Hankook talverehvid 235/60 R18 Audi Q5 890€"),
        )
        c = page(
            title="Osta.ee",
            final=f"https://www.osta.ee/?fuseaction=listing.seller&q[seller]={CTRL}",
            main="Oih... see leht mida otsisid on läinud kaduma Kontrolli aadressi või mine tagasi avalehele",
        )
        self.assertEqual(
            classify_page(u, c, "Oih... see leht mida otsisid on läinud kaduma", "BaronduVallon", CTRL),
            "found",
        )

    def test_extract_emails_reads_visible_mailto_and_cloudflare(self):
        import modules.webscraper as ws
        cf_encoded = "".join(f"{b:02x}" for b in [0x5a] + [ord(ch) ^ 0x5a for ch in "cf@example.net"])
        u = page(
            title="Contact - Example",
            final=f"https://example.com/{USER}",
            main=f"Write to Hello@Example.org or see LOGO@2X.PNG for the banner. @mention is not mail.",
            source=(f'<a href="mailto:sales%40example.ru?subject=hi">mail</a> '
                    f'<a href="/cdn-cgi/l/email-protection#{cf_encoded}">[email protected]</a> '
                    f'<script>var cfg = "bundle@cdn.example.js"; var s = "ignore@test.io";</script>'),
        )
        self.assertEqual(
            ws.extract_emails(u),
            ["cf@example.net", "hello@example.org", "sales@example.ru"],
        )
        self.assertEqual(ws.extract_emails(page(main="no mail here @ mention")), [])

    def test_check_site_found_includes_public_emails(self):
        from unittest import mock
        import modules.webscraper as ws
        found_page = page(
            title="Profile - Example",
            final=f"https://example.com/{USER}",
            main=f"Contact hello@example.org for work.",
            source=f'<a href="mailto:hello@example.org">mail</a>',
        )
        messages = []
        with mock.patch.object(ws, "_load", lambda url, delay: (found_page, "")), \
             mock.patch.object(ws, "classify_page", lambda *a, **k: "found"), \
             mock.patch.object(ws, "emit_progress", messages.append):
            res = ws.check_site("https://example.com/olegi0001", "none", user="olegi0001")
        self.assertEqual(res["verdict"], "found")
        self.assertEqual(res["emails"], ["hello@example.org"])


    def test_extract_emails_skips_footer_and_script_mailto(self):
        import modules.webscraper as ws
        u = page(
            title="Profile - Example",
            final=f"https://example.com/{USER}",
            main="",
            source=(
                f'<main><p>Owner: owner@example.org</p></main>'
                f'<footer>Help: help@platform.example.com '
                f'<a href="mailto:support@example.com">support</a></footer>'
                f'<script>var x = "mailto:script@example.org"; var cfg = "bundle@cdn.example.js";</script>'
                f'<a href="mailto:sales%40example.ru?subject=hi">mail</a>'
            ),
        )
        self.assertEqual(
            ws.extract_emails(u),
            ["owner@example.org", "sales@example.ru"],
        )

    def test_check_site_fields_reloads_profile_after_control_page(self):
        from unittest import mock
        import modules.webscraper as ws
        final = f"https://example.com/{USER}"
        profile = page(title="Profile", final=final, main=f"{USER} profile", source="<p>profile</p>")
        control = f"https://example.com/{CTRL}"
        calls = {"load": 0, "fields_url": None}

        class FakeDriver:
            current_url = ""

        drv = FakeDriver()

        def fake_load(url, delay):
            calls["load"] += 1
            drv.current_url = final
            return profile, ""

        def fake_classify(*args, **kwargs):
            drv.current_url = control
            return "found"

        def fake_extract(driver, config):
            calls["fields_url"] = driver.current_url
            return {"site": "Example"}

        with mock.patch.object(ws, "_load", fake_load), \
             mock.patch.object(ws, "classify_page", fake_classify), \
             mock.patch.object(ws, "get_driver", lambda: drv), \
             mock.patch.object(ws, "extract_fields", fake_extract), \
             mock.patch.object(ws, "emit_progress", lambda *a, **k: None):
            res = ws.check_site(final, "none", field_config={"site": {"selector": "x"}}, user=USER)
        self.assertEqual(res["verdict"], "found")
        self.assertEqual(calls["load"], 2)
        self.assertEqual(calls["fields_url"], final)
        self.assertEqual(res["data"], {"site": "Example"})


class DedupeTests(unittest.TestCase):
    def test_exact_duplicates_removed(self):
        entries = [{"site": "https://www.kaggle.com/"}, {"site": "https://www.kaggle.com/"}, {"site": "https://dev.to/"}]
        self.assertEqual(len(dedupe_sites(entries)), 2)

    def test_aliases_merged(self):
        entries = [
            {"site": "https://www.x.com/"}, {"site": "https://x.com/"},
            {"site": "https://www.twitter.com/"}, {"site": "https://twitter.com/"},
            {"site": "https://www.twitch.tv/"}, {"site": "https://m.twitch.tv/"},
            {"site": "https://dev.to/"},
        ]
        out = dedupe_sites(entries)
        self.assertEqual([e["site"] for e in out], ["https://www.x.com/", "https://www.twitch.tv/", "https://dev.to/"])

    def test_canonical_only_for_aliases(self):
        self.assertEqual(canonical_site("https://www.roblox.com/user.aspx?username="), "https://www.roblox.com/user.aspx?username=")
        self.assertEqual(canonical_site("https://play.google.com/store/apps/developer?id="), "https://play.google.com/store/apps/developer?id=")

    def test_aliases_loaded_from_sites_json(self):
        self.assertEqual(canonical_site("https://m.twitch.tv/"), "https://www.twitch.tv/")
        self.assertEqual(canonical_site("https://x.com/"), "https://www.x.com/")
        self.assertEqual(canonical_site("https://twitter.com/"), "https://www.x.com/")
        self.assertEqual(canonical_site("https://www.twitter.com/"), "https://www.x.com/")

    def test_markers_loaded_from_json(self):
        import modules.webscraper as ws
        self.assertIn("just a moment", ws.BLOCKED_MARKERS)
        self.assertIn("performing security verification", ws.BLOCKED_SOURCE_MARKERS)
        self.assertIn("err_name_not_resolved", ws.CHROME_ERROR_MARKERS)
        self.assertIn("страница не найдена", ws.NOT_FOUND_TITLE_MARKERS)
        self.assertIn("resource not found", ws.NOT_FOUND_TEXT_MARKERS)
        self.assertIn("authentication", ws.AUTH_TITLE_MARKERS)
        self.assertIn("err_internet_disconnected", ws.TRANSIENT_DRIVER_ERROR_MARKERS)
        self.assertIn("http 403", ws.BLOCKED_MARKERS)
        self.assertIn("403 error", ws.BLOCKED_MARKERS)
        self.assertIn("доступ к сайту", ws.BLOCKED_MARKERS)
        self.assertIn("attention required", ws.BLOCKED_MARKERS)

    def test_new_sites_present_in_sites_json(self):
        import json
        import modules.webscraper as ws
        with open(ws._SITES_FILE, encoding="utf-8") as f:
            entries = json.load(f)
        by_site = {e["site"]: e for e in entries}
        self.assertGreaterEqual(len(entries), 350)
        for site in (
            "https://www.livejournal.com/profile?user=",
            "https://www.osta.ee/?fuseaction=listing.seller&q[seller]=",
            "https://www.babyblog.ru/user/",
            "https://www.iha.ee/users/",
            "https://www.amoremi.ee/user/",
            "https://neanky.ee/user/",
        ):
            self.assertIn(site, by_site)
        self.assertEqual(by_site["https://www.iha.ee/users/"]["nsfw"], "true")
        self.assertEqual(
            by_site["https://www.osta.ee/?fuseaction=listing.seller&q[seller]="]["errorMessage"],
            "Oih... see leht mida otsisid on läinud kaduma",
        )

    def test_chrome_user_agent_has_no_headless_marker(self):
        import modules.webscraper as ws
        self.assertIn("Chrome/", ws.CHROME_USER_AGENT)
        self.assertNotIn("HeadlessChrome", ws.CHROME_USER_AGENT)

    def test_warmup_config_and_title_readiness(self):
        import modules.webscraper as ws
        self.assertIn("qrator_jsid2", ws._WARMUP_SITES["babyblog.ru"]["cookies"])
        self.assertFalse(ws._warm_title_ready("", "babyblog.ru"))
        self.assertFalse(ws._warm_title_ready("babyblog.ru", "babyblog.ru"))
        self.assertFalse(ws._warm_title_ready("HTTP 403", "babyblog.ru"))
        self.assertFalse(ws._warm_title_ready("Just a moment...", "babyblog.ru"))
        self.assertTrue(ws._warm_title_ready("БэбиБлог — беременность, роды и материнство", "babyblog.ru"))

    def test_cookie_to_cdp_params(self):
        import modules.webscraper as ws
        params = ws._cookie_to_cdp_params({
            "name": "qrator_jsid2", "value": "abc", "domain": ".babyblog.ru",
            "path": "/", "secure": True, "httpOnly": True, "sameSite": "None",
            "expiry": 1797790572.5,
        })
        self.assertEqual(params["name"], "qrator_jsid2")
        self.assertTrue(params["httpOnly"])
        self.assertEqual(params["sameSite"], "None")
        self.assertEqual(params["expires"], 1797790572.5)

    def test_get_driver_sets_normal_user_agent(self):
        import modules.webscraper as ws
        captured = {}

        class _FakeChrome:
            def set_page_load_timeout(self, _s):
                pass

            def quit(self):
                pass

        def fake_chrome(options=None):
            captured["options"] = options
            return _FakeChrome()

        orig_chrome = ws.webdriver.Chrome
        orig_tls = getattr(ws._thread_local, "driver", None)
        orig_warmed = getattr(ws._thread_local, "warmed_hosts", None)
        ws.webdriver.Chrome = fake_chrome
        ws._thread_local.driver = None
        try:
            ws.get_driver()
            ua_args = [a for a in captured["options"].arguments if a.startswith("--user-agent=")]
            self.assertEqual(len(ua_args), 1)
            self.assertIn("Chrome/", ua_args[0])
            self.assertNotIn("HeadlessChrome", ua_args[0])
        finally:
            ws.webdriver.Chrome = orig_chrome
            ws._thread_local.driver = orig_tls
            if orig_warmed is None:
                if hasattr(ws._thread_local, "warmed_hosts"):
                    delattr(ws._thread_local, "warmed_hosts")
            else:
                ws._thread_local.warmed_hosts = orig_warmed
            ws.close_all_drivers()


class ParallelTests(unittest.TestCase):
    def test_ordered_host_tasks_separates_same_host(self):
        from modules.modules import _ordered_host_tasks
        entries = [
            {"site": "https://a.test/one/", "errorMessage": "x"},
            {"site": "https://b.test/two/", "errorMessage": "x"},
            {"site": "https://a.test/three/", "errorMessage": "x"},
            {"site": "https://c.test/four/", "errorMessage": "x"},
        ]
        tasks = _ordered_host_tasks(entries, "olegi0001", None, 2)
        order = [t[0] for t in tasks]
        self.assertEqual(order[0], 1)
        # second task must not be the other a.test entry (idx 3)
        self.assertNotEqual(order[1], 3)
        self.assertEqual(sorted(order), [1, 2, 3, 4])

    def test_host_lock_serializes_same_host(self):
        import threading
        from modules.webscraper import _host_lock, _site_host_key
        self.assertIs(_host_lock("a.test"), _host_lock("a.test"))
        self.assertIsNot(_host_lock("a.test"), _host_lock("b.test"))
        entered = []
        lock = _host_lock(_site_host_key("https://www.a.test/x/"))

        def grab(name):
            with lock:
                entered.append(name)
                threading.Event().wait(0.05)

        threads = [threading.Thread(target=grab, args=(n,)) for n in ("one", "two")]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=2)
        self.assertEqual(sorted(entered), ["one", "two"])

    def test_thread_local_drivers_are_distinct(self):
        import threading
        import modules.webscraper as ws
        made = []

        class _FakeChrome:
            def __init__(self):
                made.append(self)

            def set_page_load_timeout(self, _s):
                pass

            def quit(self):
                pass

        orig_chrome = ws.webdriver.Chrome
        orig_tls = getattr(ws._thread_local, "driver", None)
        ws.webdriver.Chrome = lambda options=None: _FakeChrome()
        ws._thread_local.driver = None
        drivers = []
        try:
            def run():
                drivers.append(ws.get_driver())

            threads = [threading.Thread(target=run) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=2)
            self.assertEqual(len(drivers), 2)
            self.assertIsNot(drivers[0], drivers[1])
            self.assertEqual(len(made), 2)
        finally:
            ws.webdriver.Chrome = orig_chrome
            ws._thread_local.driver = orig_tls
            ws.close_all_drivers()

    def test_scan_webscraper_workers2_collects_and_orders(self):
        import contextlib
        from unittest import mock
        import modules.webscraper as ws
        from modules.modules import scan_webscraper
        calls = {"n": 0}

        def fake_check(url, *args, **kwargs):
            calls["n"] += 1
            if "found.test" in url:
                return {"url": url, "found": True, "status": 200, "verdict": "found"}
            if "unknown.test" in url:
                return {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "blocked"}
            return None

        out = io.StringIO()
        with mock.patch.object(ws, "_check_one") as mock_one:
            def side(task):
                idx, entry, user, delay, fields = task
                url = entry.get("site", "") + user
                return idx, fake_check(url)
            mock_one.side_effect = side
            with mock.patch.object(ws, "progress_start", lambda *a, **k: None), \
                 mock.patch.object(ws, "progress_active", lambda *a, **k: None), \
                 mock.patch.object(ws, "progress_done", lambda *a, **k: None), \
                 mock.patch.object(ws, "progress_stop", lambda *a, **k: None), \
                 mock.patch.object(ws, "close_all_drivers", lambda *a, **k: True), \
                 mock.patch.object(ws, "emit_progress", lambda *a, **k: None), \
                 contextlib.redirect_stdout(out):
                results = scan_webscraper("olegi0001", skip_headers=True, workers=2)
        self.assertGreater(len(results), 10)
        self.assertTrue(all(r.get("verdict") and r.get("reason") for r in results))
        self.assertTrue(any(r.get("verdict") == "not_found" for r in results))
        text = out.getvalue()
        self.assertIn("Found", text)

    def test_parallel_progress_counter_counts_finished_sites_from_one(self):
        import contextlib
        import re
        import time
        from unittest import mock
        import modules.modules as mod
        import modules.webscraper as ws
        from modules.modules import scan_webscraper

        entries = [
            {"site": f"https://s{i}.test/u/", "errorMessage": "none"}
            for i in range(6)
        ]

        def fake_check_task(task):
            idx, entry, user, delay, fields = task
            # Finish out of submission order on purpose.
            time.sleep(0.02 if idx % 2 else 0.005)
            url = entry["site"] + user
            if idx == 2:
                return idx, {"url": url, "found": True, "status": 200, "verdict": "found", "reason": "found"}
            return idx, {"url": url, "found": False, "status": None, "verdict": "not_found", "reason": "not_found"}

        out = io.StringIO()
        with mock.patch.object(mod.json, "load", return_value=entries), \
             mock.patch.object(ws, "_check_one", side_effect=fake_check_task), \
             mock.patch.object(ws, "close_all_drivers", lambda *a, **k: True), \
             contextlib.redirect_stdout(out):
            results = scan_webscraper("olegi0001", skip_headers=True, workers=2)

        lines = [line for line in out.getvalue().splitlines() if re.match(r"^\[\d+/6\] ", line)]
        self.assertEqual(len(lines), 6)
        counters = [int(line.split("/")[0][1:]) for line in lines]
        self.assertEqual(counters, [1, 2, 3, 4, 5, 6])
        self.assertTrue(all("workers=" not in line for line in lines))
        self.assertEqual(len(results), 6)


class ScanWebscraperTests(unittest.TestCase):
    def test_scan_webscraper_collects_all_verdicts_without_checked_error(self):
        import contextlib
        from unittest import mock
        import modules.webscraper as webscraper
        from modules.modules import scan_webscraper

        calls = {"n": 0}

        def fake_check(url, *args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return {"url": url, "found": True, "status": 200, "verdict": "found"}
            if calls["n"] == 2:
                return {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "blocked"}
            return None

        out = io.StringIO()
        with mock.patch.object(webscraper, "check_site", side_effect=fake_check), \
             mock.patch.object(webscraper, "progress_start", lambda *a, **k: None), \
             mock.patch.object(webscraper, "progress_active", lambda *a, **k: None), \
             mock.patch.object(webscraper, "progress_done", lambda *a, **k: None), \
             mock.patch.object(webscraper, "progress_stop", lambda *a, **k: None), \
             mock.patch.object(webscraper, "emit_progress", lambda *a, **k: None), \
             contextlib.redirect_stdout(out):
            results = scan_webscraper("olegi0001", skip_headers=True)

        self.assertGreater(len(results), 2)
        self.assertEqual(results[0]["verdict"], "found")
        self.assertEqual(results[0]["reason"], "found")
        self.assertEqual(results[1]["verdict"], "unknown")
        self.assertEqual(results[1]["reason"], "blocked")
        self.assertEqual(results[2]["verdict"], "not_found")
        self.assertEqual(results[2]["reason"], "not_found")
        self.assertTrue(all("verdict" in r and "reason" in r for r in results))
        text = out.getvalue()
        self.assertIn("Found (1):", text)
        self.assertIn("Unknown: 1 (blocked 1)", text)
        self.assertIn("Not found:", text)


class ReportTests(unittest.TestCase):
    def test_report_lists_found_unknown_reasons_and_not_found(self):
        from modules.modules import format_webscraper_report
        results = [
            {"url": "https://a.test/u", "found": True, "verdict": "found", "status": 200},
            {"url": "https://b.test/u", "found": False, "verdict": "not_found", "status": None, "reason": "not_found"},
            {"url": "https://c.test/u", "found": False, "verdict": "unknown", "status": None, "reason": "blocked"},
            {"url": "https://d.test/u", "found": False, "verdict": "unknown", "status": None, "reason": "dns"},
            {"url": "https://e.test/u", "found": False, "verdict": "unknown", "status": None, "reason": "blocked"},
        ]
        report = format_webscraper_report(results, total=5)
        self.assertEqual(
            report.splitlines(),
            [
                "Found (1):",
                "  https://a.test/u",
                "Unknown: 3 (blocked 2, dns 1)",
                "Not found: 1",
            ],
        )

    def test_report_shows_checked_count_when_interrupted(self):
        from modules.modules import format_webscraper_report
        report = format_webscraper_report([], total=308)
        self.assertIn("Found: none", report)
        self.assertIn("Checked: 0/308 sites", report)

    def test_colored_report_and_driver_error_text(self):
        from modules.modules import format_webscraper_report
        from modules.webscraper import _driver_error_text
        results = [
            {"url": "https://a.test/u", "found": True, "verdict": "found", "status": 200},
            {"url": "https://c.test/u", "found": False, "verdict": "unknown", "status": None, "reason": "blocked"},
        ]
        plain = format_webscraper_report(results, total=2)
        colored = format_webscraper_report(results, total=2, color=True, results_path="~/olegi0001.json")
        self.assertNotIn("\x1b", plain)
        self.assertIn("\x1b[", colored)
        self.assertIn("Results: ~/olegi0001.json", colored)
        self.assertEqual(_driver_error_text("x  \n  y"), "x y")
        long_text = _driver_error_text("y" * 300)
        self.assertLessEqual(len(long_text), 120)
        self.assertTrue(long_text.endswith("..."))

    def test_timeout_snapshot_retry_after_driver_restart(self):
        import modules.webscraper as mod
        from selenium.common.exceptions import TimeoutException
        calls = {"gets": 0, "restarts": 0}

        class _FakeDriver:
            def set_page_load_timeout(self, _s):
                pass

            def get(self, _url):
                calls["gets"] += 1
                if calls["gets"] == 1:
                    raise TimeoutException("timeout")

            def execute_script(self, _s):
                pass

            def quit(self):
                pass

        good = {
            "title": "ok",
            "final": "https://example.com/olegi0001",
            "main": "x" * 80,
            "body": "x" * 80,
            "source": "x" * 80,
        }
        bad = {"title": "", "final": "https://example.com/other", "main": "", "body": "", "source": ""}
        orig_get_driver = mod.get_driver
        orig_restart = mod._restart_driver
        orig_snapshot = mod._page_snapshot
        orig_sleep = mod.time.sleep
        orig_emit = mod.emit_progress
        orig_show_all = mod._show_all
        messages = []
        mod.get_driver = lambda: mod.driver
        mod._restart_driver = lambda: calls.__setitem__("restarts", calls["restarts"] + 1)
        mod._page_snapshot = lambda: dict(good) if calls["gets"] >= 2 else dict(bad)
        mod.time.sleep = lambda _s: None
        mod.emit_progress = messages.append
        mod._show_all = True
        mod.driver = _FakeDriver()
        try:
            page, err = mod._load("https://example.com/olegi0001", 2)
        finally:
            mod.get_driver = orig_get_driver
            mod._restart_driver = orig_restart
            mod._page_snapshot = orig_snapshot
            mod.time.sleep = orig_sleep
            mod.emit_progress = orig_emit
            mod._show_all = orig_show_all
        self.assertEqual(err, "")
        self.assertIsNotNone(page)
        self.assertEqual(calls["gets"], 2)
        self.assertEqual(calls["restarts"], 1)
        self.assertTrue(any("restarting browser and retrying once" in m for m in messages))
        self.assertFalse(any("fresh Chrome" in m for m in messages))


class ProgressTests(unittest.TestCase):
    def test_non_tty_prints_compact_line_per_finished_site(self):
        from modules.webscraper import progress_start, progress_active, progress_done, progress_stop
        stream = io.StringIO()
        progress_start(308, stream=stream, tty=False)
        try:
            progress_active(1, "https://example.com/olegi0001")
            progress_done(1, "https://example.com/olegi0001", found=False)
            progress_done(2, "https://example.org/olegi0001", found=True)
        finally:
            progress_stop()
        self.assertEqual(
            stream.getvalue(),
            "[1/308] https://example.com/olegi0001\n"
            "[2/308] https://example.org/olegi0001\n",
        )
        self.assertNotIn("workers=", stream.getvalue())
        self.assertNotIn("\x1b", stream.getvalue())

    def test_tty_spinner_counts_done_and_is_erased_before_result_and_at_stop(self):
        from modules.webscraper import progress_start, progress_active, progress_done, progress_stop, emit_progress
        stream = _FakeTTY()
        progress_start(308, stream=stream, tty=True)
        try:
            progress_active(24, "https://example.com/olegi0001")
            emit_progress("[TIMEOUT] example.com - page load timed out")
            progress_done(24, "https://example.com/olegi0001", found=True)
        finally:
            progress_stop()
        out = stream.getvalue()
        self.assertIn("\r\x1b[K| [0/308] 0% https://example.com/olegi0001", out)
        self.assertIn("\r\x1b[K[TIMEOUT] example.com - page load timed out\n", out)
        self.assertIn("\r\x1b[K| [1/308] 0% found 1 https://example.com/olegi0001", out)
        self.assertNotIn("workers=", out)
        self.assertTrue(out.endswith("\r\x1b[K"))

    def test_progress_text_strips_ansi_and_clips_url(self):
        from modules.webscraper import _clean_progress_text, _clip_progress_text
        self.assertEqual(
            _clean_progress_text("https://x.test/\x1b[31m\nbad"),
            "https://x.test/bad",
        )
        self.assertEqual(_clip_progress_text("abcdefghij", 8), "abcde...")
        self.assertEqual(_clip_progress_text("short", 8), "short")

    def test_dns_error_names_host_not_full_url(self):
        from unittest import mock
        import modules.webscraper as ws
        messages = []
        with mock.patch.object(ws, "_load", lambda url, delay: (None, "dns")), \
             mock.patch.object(ws, "_show_all", True), \
             mock.patch.object(ws, "emit_progress", messages.append):
            res = ws.check_site(
                "https://forum.3dnews.ru/member.php?username=olegi0001",
                "none", user="olegi0001",
            )
        self.assertEqual(res["reason"], "dns")
        self.assertEqual(len(messages), 1)
        self.assertIn("[DNS]", messages[0])
        self.assertIn("forum.3dnews.ru - host not found", messages[0])
        self.assertNotIn("Could not resolve", messages[0])
        self.assertNotIn("username=", messages[0])

    def test_final_timeout_message_says_skipped(self):
        from unittest import mock
        import modules.webscraper as ws
        messages = []
        with mock.patch.object(ws, "_load", lambda url, delay: (None, "timeout")), \
             mock.patch.object(ws, "_show_all", True), \
             mock.patch.object(ws, "emit_progress", messages.append):
            res = ws.check_site("https://hubpages.com/olegi0001", "none", user="olegi0001")
        self.assertEqual(res["reason"], "timeout")
        self.assertEqual(len(messages), 1)
        self.assertIn("hubpages.com - page still did not load; skipped", messages[0])

    def test_shutdown_event_stops_check_without_loading(self):
        from unittest import mock
        import modules.modules as mod
        import modules.webscraper as ws
        ws.shutdown_event.clear()
        try:
            mod.handle_sigint(None, None)
            self.assertTrue(ws.shutdown_event.is_set())
            with mock.patch.object(ws, "_load") as load:
                res = ws.check_site("https://example.com/olegi0001", "none", user="olegi0001")
            self.assertEqual(res["reason"], "interrupted")
            load.assert_not_called()
        finally:
            ws.shutdown_event.clear()


if __name__ == "__main__":
    unittest.main(verbosity=2)
