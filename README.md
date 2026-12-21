![Tookie-osint-logo-newtext-480x480](https://github.com/Alfredredbird/tookie-osint/assets/105014217/67bab5b4-f537-4f05-8a7b-c9fc3a16d256)



![GitHub contributors](https://img.shields.io/github/contributors/alfredredbird/tookie-osint)
![GitHub code size in bytes](https://img.shields.io/github/languages/code-size/alfredredbird/tookie-osint)
![GitHub forks](https://img.shields.io/github/forks/alfredredbird/tookie-osint?logoColor=ffff&color=%23ff0000)
![GitHub Repo stars](https://img.shields.io/github/stars/alfredredbird/tookie-osint?color=%2332cd32)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)


# (Tookie-OSINT V4 is here!)
Tookie-OSINT has been re-written 100% from scratch for ultimate performance!
Translations are still not ready yet.
The wiki and readme are going through some changes. 

## 🌐 Language

> Select your language / 言語を選択してください / 选择你的语言 / Sélectionnez votre langue / Seleccione su idioma / Wählen Sie Ihre Sprache / Выберите язык / اختر لغتك / زبان خود را انتخاب کنید / Selecione seu idioma / Scegli la tua lingua / 선택 언어 / Pilih bahasa Anda / בחר את השפה שלך / अपनी भाषा चुनें / Valitse kieli / 選擇您的語言 / Dilinizi seçin

| [English](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.en.md) | [Türkçe](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.tr.md) | [日本語](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.ja.md) | [简体中文](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.zh-cn.md) | [繁體中文](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.zh-tw.md) | [Français](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.fr.md) | [Español](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.es.md) | [Deutsch](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.de.md) | [Русский](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.ru.md) | [Português](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.pt.md) | [Italiano](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.it.md) | [فارسی](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.fa.md) | [العربية](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.ar.md) | [हिन्दी](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.hi.md) | [Suomi](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.fi.md) | [עברית](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.he.md) |
| [Bahasa Indonesia](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.id.md) |

<!--
デバッグ用: 言語切り替えテーブルが正しく表示されているか確認してください。
If you find any issues with the language links, please open an issue or PR.
-->

# 🔎 Overview
Tookie-osint has a simple-to-use UI and is really straightforward.
The main idea of Tookie-osint is to discover usernames that are requested from an input.
Tookie-osint is similar to the tool called Sherlock. It discovers all the user accounts across different websites and Tookie-osint is successful at this task almost 80% of the time.
Our tool was created by me and the community and is available for your use.
I do not take responsibility for any malicious actions and/or responsibility caused by my tool. :(
Please note that Tookie-osint was created to help new programmers or pentesters get into the world of OSINT. My end term goal is to make Tookie-osint as perfect as I can and make it easy for new programmers to understand. Also take note that Tookie-osint is optimized for Python 3.12. If you want to contribute, make a fork and make a pull request to submit your changes. :D
<img width="940" height="1299" alt="image" src="https://github.com/user-attachments/assets/bdd71b8b-2145-4d6d-9eec-36f7666a5673" />


# 📦 Kali Installation
Tookie-OSINT is now on the Kali Linux Package source!
You can install with:

    sudo apt install tookie-osint

Read more [here](https://www.kali.org/tools/tookie-osint/)

# 📦 Linux Installation
The requirements will be automatically installed.

    git clone https://github.com/alfredredbird/tookie-osint.git
    cd tookie-osint
    chmod +x install.sh
    sudo ./install.sh

# 📦 Debian Based Installation
The requirements will be automatically installed.

    download debian packaged from
    https://github.com/Alfredredbird/tookie-osint/releases
    
    sudo dpkg -i tookie-osint.deb

# 📦 Other Installations
You can find more install instructions on the Wiki.

    git clone https://github.com/alfredredbird/tookie-osint
    cd tookie-osint
    python3 -m venv venv
    source venv/bin/activate
    pip3 install -r requirements.txt
    python3 brib.py

### Local Web UI

Append `--webui` to a normal scan to open the local results viewer when the
scan finishes:

    tookie-osint -u johndoe -WU

The UI listens only on `127.0.0.1:5000` and loads the results of that CLI run.
You can also import an existing JSON, CSV, or TXT export to review and filter
it in the browser. Imported files are read locally by the browser. The UI
detects the system language and currently supports German and English; other
system languages default to English.

# 💻 Tested OS

<table>
    <tr>
        <th>Operative system</th>
        <th> Version </th>
    </tr>
    <tr>
        <td>MacOS</td>
        <td> Monterey 12.6.7 </td>
    </tr>
    <tr>
        <td>Windows</td>
        <td>11/10</td>
    </tr>
 <tr>
        <td>Termux</td>
        <td>0.118.0</td>
    </tr>
    <tr>
        <td>Kali linux</td>
        <td> Rolling / Sana</td>
    </tr>
    <tr>
        <td>Parrot OS</td>
        <td>3.1 </td>
    </tr>
    <tr>
        <td>Ubuntu</td>
        <td>22.04/20.04 </td>
    </tr>
    <tr>
        <td>Debian</td>
        <td>10.00 </td>
    </tr>
   <tr>
        <td>Alpine</td>
        <td>3.10 </td>
    </tr>
  <tr>
        <td>Fedora</td>
        <td>v33</td>
    </tr>
  <tr>
        <td>Arch Linux</td>
        <td>2021.07.01</td>
    </tr>
  <tr>
        <td>Manjaro</td>
        <td>21</td>
    </tr>
   <tr>
        <td>Void</td>
        <td>Rolling Release</td>
    </tr>
</table>

# 📖 Requirements

There Is A Lot Lol

- colorama 
- requests
- argparse
- selenium 
- webdriver-manager 

# 🗣️Supported Wiki Languages
(we need translators 😭)
(The following languages may need updating)
- [x] English
- [X] Italian
- [X] Hebrew
- [X] Spanish
- [X] French
- [X] Arabic
- [X] German
- [X] Hindi
- [X] Russian
- [X] Portuguese
- [X] Indonesian
- [X] Finnish
- [X] Chinese traditional
- [X] Chinese Simplified
- [X] Japanese
- [X] Farsi
- [X] Turkish

# 🤖 Use Of Ai
While we do love the pull requets and bug fixes submitted,
we do like to limit the ammount of Ai bug fixes. 
Tookie-OSINT should be atleast 90% humman made.
So please keep that in mind when making pull requests!
(This doesnt mean you cant submit a PR)

# 📕 Upcoming Features
 (They Are Great First Issues :D)
- [X] Scripting support
- [X] Tor Searching 
- [X] WebUi (local result viewer)
- [X] Webscraper
- [X] Data Webscrapping
- [ ] Phone Number OSINT
- [ ] Custom Plugins
- [ ] Translation implementation
- [ ] Detailed Reports (in beta)
- [ ] Email OSINT (in beta)
- [x] CSV
- [ ] GUI
- [X] More Accurate Results
- [ ] Auto Open Discovered URLs
- [X] Restore File
- [X] Web Hooks (in beta)
- [x] Headless mode
- [x] Automation
- [X] Threading

# 🍿 Showcase
Tookie-osint has a wide variety of options to use.
Using `-h` shows the help menu.

<img width="769" height="1032" alt="image" src="https://github.com/user-attachments/assets/9ed8b048-42b0-49e8-86ef-923e6a6d5851" />


# ⁉️ Need Help?
Check out https://github.com/alfredredbird/tookie-osint/issues or the WiKi for help.
Still Need Help? Contact And Discord Server Below :D

# 🤔 Cant Find The WebSite Your Looking For?
Make a pull request or a bug report with the site and we will add it. :D

# 📗 Info:

<table>
    <tr>
        <th>Wiki</th>
        <th>https://github.com/alfredredbird/tookie-osint/wiki</th>
    </tr>
   <tr>
        <th>Releases</th>
        <th>https://github.com/alfredredbird/tookie-osint/releases</th>
    </tr>
    <tr>
        <th>Contributors</th>
        <th>https://github.com/alfredredbird/tookie-osint/graphs/contributors</th>
    </tr>
</table>

# 📙 Articles
There has been several articles written about our tool. Feal free to check them out :D  Theses articles belong to their respectful owners.
<table>
    <tr>
        <th>Sherlockeye</th>
        <th>https://sherlockeye.io/blog/tookie-osint-what-it-is-how-it-works</th>
    </tr>
    <tr>
        <th>Habr</th>
        <th>https://habr.com/ru/news/757502/</th>
    </tr>
    <tr>
        <th>Habr</th>
        <th>https://habr.com/ru/amp/publications/769690/</th>
    </tr>

   <tr>
        <th>Speka Media</th>
        <th>https://speka.media/rozrobniki-predstavili-alfred-vidkritu-utilitu-dlya-osint-pygwkp</th>
    </tr>
    <tr>
        <th>Sibnet</th>
        <th>https://info.sibnet.ru/article/646445/</th>
    </tr>
    <tr>
        <th>Medevel</th>
        <th>https://medevel.com/31-osint-tools/</th>
    </tr>
    <tr>
        <th>Medium</th>
        <th>https://medium.com/age-of-awareness/osint-unleashed-the-5-best-tools-for-cyber-investigators-8ff08fe9a4ba</th>
    </tr>
    <tr>
        <th>Kali Linux Tutorials</th>
        <th>https://kalilinuxtutorials.com/tookie-osint/</th>
    </tr>
    <tr>
        <th>JJ Gallego</th>
        <th>https://medium.com/cyberscribers-exploring-cybersecurity/osint-for-nicknames-tookie-osint-1364a3c87acf</th>
    </tr>
    <tr>
        <th>Termux Commands</th>
        <th>https://tools.termuxcommands.com/tookie-osint-in-termux-installation-and-usage-guide/</th>
    </tr>
   
  




</table>

# 🌴 Branches
Branches for development
[Main Branch](https://github.com/Alfredredbird/tookie-osint/)
[Debain Based Distro's](https://github.com/Alfredredbird/tookie-osint/tree/debianAndKali)
[GitHub Pages](https://github.com/Alfredredbird/tookie-osint/tree/gh-pages)
[Tookie-OSINT V1](https://github.com/Alfredredbird/tookie-osint/tree/tookie-osint-v1)
[Development](https://github.com/Alfredredbird/tookie-osint/tree/dev) 

# 🎬 Official Tutorials

- https://www.youtube.com/watch?v=crMN_SI7n40&t=2s
- https://www.youtube.com/watch?v=8ciMPAJMB2g
- V4 tutorial is coming soon!
  
# 📘 Contact

- Twitter: https://twitter.com/alfredredbird1

# 🛠 Other Tools

Other tools in the fleet:
- Bibi-Bird (beta): https://github.com/alfredredbird/Bibi-Bird
- Open-Wrecks: https://github.com/Alfredredbird/Open-Wrecks


# 🤝 Partnership
Want to partner with the tookie-osint project? Feel free to reach out.


Partners:
- [X-OSINT](https://github.com/TermuxHackz/X-osint) ~ TermuxHackz
- [GHPM](https://github.com/smoke-wolf/GitHub-Package-Manager) ~ Smoke-Wolf
- [GXSUID](https://github.com/mrofcodyx/gxsuid) ~ mr_ofcodyx
- EliteGreyIT
