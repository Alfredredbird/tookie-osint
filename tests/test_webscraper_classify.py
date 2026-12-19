from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.webscraper import classify_page, dedupe_sites, canonical_site  # noqa: E402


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

    def test_chrome_error_unknown(self):
        u = page(title="example.com", final=f"https://example.com/{USER}", main="This site can't be reached", source="ERR_NAME_NOT_RESOLVED")
        self.assertEqual(classify_page(u, None, "no such user", USER, CTRL), "unknown")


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
