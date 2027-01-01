![Tookie-osint-logo-newtext-480x480](https://github.com/Alfredredbird/tookie-osint/assets/105014217/67bab5b4-f537-4f05-8a7b-c9fc3a16d256)



![GitHub contributors](https://img.shields.io/github/contributors/alfredredbird/tookie-osint)
![GitHub code size in bytes](https://img.shields.io/github/languages/code-size/alfredredbird/tookie-osint)
![GitHub forks](https://img.shields.io/github/forks/alfredredbird/tookie-osint?logoColor=ffff&color=%23ff0000)
![GitHub Repo stars](https://img.shields.io/github/stars/alfredredbird/tookie-osint?color=%2332cd32)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)


# (Tookie-OSINT V4 வந்துவிட்டது!)
உச்சகட்டச் செயல்திறனுக்காக Tookie-OSINT முற்றிலும் புதிதாக, 100% அடியிலிருந்து மீண்டும் எழுதப்பட்டுள்ளது!
மொழிபெயர்ப்புகள் இன்னும் தயாராகவில்லை.
Wiki-யிலும் readme-யிலும் சில மாற்றங்கள் செய்யப்பட்டு வருகின்றன.

## 🌐 மொழி

> உங்கள் மொழியைத் தேர்ந்தெடுக்கவும்

| [English](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.en.md) | [Türkçe](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.tr.md) | [日本語](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.ja.md) | [简体中文](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.zh-cn.md) | [繁體中文](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.zh-tw.md) | [Français](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.fr.md) | [Español](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.es.md) | [Deutsch](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.de.md) | [Русский](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.ru.md) | [Português](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.pt.md) | [Italiano](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.it.md) | [فارسی](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.fa.md) | [العربية](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.ar.md) | [हिन्दी](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.hi.md) | [Suomi](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.fi.md) | [עברית](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.he.md) |
| [Bahasa Indonesia](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.id.md) | [தமிழ்](https://github.com/Alfredredbird/tookie-osint/blob/main/docs/readmelang/README.ta.md) |

<!--
பிழைத்திருத்தத்திற்கு: மொழி மாற்று அட்டவணை சரியாகக் காட்டப்படுகிறதா என்பதைச் சரிபார்க்கவும்.
மொழி இணைப்புகளில் ஏதேனும் சிக்கல் இருந்தால், ஒரு issue அல்லது PR திறக்கவும்.
-->

# 🔎 மேலோட்டம்
Tookie-osint பயன்படுத்த எளிதான பயனர் இடைமுகத்தைக் கொண்டது; மிகவும் நேரடியானது.
உள்ளீடாகக் கொடுக்கப்படும் பயனர்பெயர்களைக் கண்டறிவதே Tookie-osint-இன் முக்கிய நோக்கம்.
Tookie-osint என்பது Sherlock என்ற கருவியைப் போன்றது. இது பல்வேறு இணையதளங்களில் உள்ள அனைத்துப் பயனர் கணக்குகளையும் கண்டறிகிறது; இந்தப் பணியில் Tookie-osint கிட்டத்தட்ட 80% நேரம் வெற்றி பெறுகிறது.
எங்கள் கருவி என்னாலும் சமூகத்தினராலும் உருவாக்கப்பட்டது; நீங்கள் பயன்படுத்தக் கிடைக்கிறது.
என் கருவியைக் கொண்டு செய்யப்படும் எந்தத் தீங்கான செயல்களுக்கும், அதனால் ஏற்படும் விளைவுகளுக்கும் நான் பொறுப்பேற்கவில்லை. :(
புதிய நிரலாளர்களும் ஊடுருவல் சோதனையாளர்களும் (pentesters) OSINT உலகில் நுழைய உதவுவதற்காகவே Tookie-osint உருவாக்கப்பட்டது என்பதைக் கவனிக்கவும். Tookie-osint-ஐ என்னால் இயன்றவரை முழுமையானதாக ஆக்குவதும், புதிய நிரலாளர்கள் எளிதாகப் புரிந்துகொள்ளும்படி செய்வதும் என் இறுதி இலக்கு. Tookie-osint, Python 3.12-க்கு ஏற்ப மேம்படுத்தப்பட்டுள்ளது என்பதையும் கவனிக்கவும். நீங்கள் பங்களிக்க விரும்பினால், ஒரு fork உருவாக்கி, உங்கள் மாற்றங்களைச் சமர்ப்பிக்க pull request அனுப்பவும். :D
<img width="940" height="1299" alt="image" src="https://github.com/user-attachments/assets/bdd71b8b-2145-4d6d-9eec-36f7666a5673" />


# 📦 Kali நிறுவல்
Tookie-OSINT இப்போது Kali Linux தொகுப்பு மூலத்தில் (package source) உள்ளது!
இவ்வாறு நிறுவலாம்:

    sudo apt install tookie-osint

மேலும் படிக்க [இங்கே](https://www.kali.org/tools/tookie-osint/)

# 📦 Linux நிறுவல்
தேவையானவை தானாகவே நிறுவப்படும்.

    git clone https://github.com/alfredredbird/tookie-osint.git
    cd tookie-osint
    chmod +x install.sh
    sudo ./install.sh

# 📦 Debian அடிப்படையிலான நிறுவல்
தேவையானவை தானாகவே நிறுவப்படும்.

Debian தொகுப்பை இங்கிருந்து பதிவிறக்கவும்:
https://github.com/Alfredredbird/tookie-osint/releases

    sudo dpkg -i tookie-osint.deb

# 📦 பிற நிறுவல் முறைகள்
மேலும் நிறுவல் வழிமுறைகளை Wiki-யில் காணலாம்.

    git clone https://github.com/alfredredbird/tookie-osint
    cd tookie-osint
    python3 -m venv venv
    source venv/bin/activate
    pip3 install -r requirements.txt
    python3 brib.py

### உள்ளூர் Web UI

ஸ்கேன் முடிந்ததும் உள்ளூர் முடிவுப் பார்வையாளரைத் திறக்க, வழக்கமான ஸ்கேன் கட்டளையுடன் `--webui` சேர்க்கவும்:

    tookie-osint -u johndoe -WU

இந்த UI `127.0.0.1:5000` முகவரியில் மட்டுமே இயங்கும்; அந்த CLI ஓட்டத்தின் முடிவுகளை ஏற்றும்.


# 💻 சோதிக்கப்பட்ட இயங்குதளங்கள்

<table>
    <tr><th>இயங்குதளம்</th><th>பதிப்பு</th></tr>
    <tr><td>MacOS</td><td>Monterey 12.6.7</td></tr>
    <tr><td>Windows</td><td>11/10</td></tr>
    <tr><td>Termux</td><td>0.118.0</td></tr>
    <tr><td>Kali linux</td><td>Rolling / Sana</td></tr>
    <tr><td>Parrot OS</td><td>3.1</td></tr>
    <tr><td>Ubuntu</td><td>22.04/20.04</td></tr>
    <tr><td>Debian</td><td>10.00</td></tr>
    <tr><td>Alpine</td><td>3.10</td></tr>
    <tr><td>Fedora</td><td>v33</td></tr>
    <tr><td>Arch Linux</td><td>2021.07.01</td></tr>
    <tr><td>Manjaro</td><td>21</td></tr>
    <tr><td>Void</td><td>Rolling Release</td></tr>
</table>

# 📖 தேவைகள்

நிறைய இருக்கிறது, ஹாஹா

- colorama
- requests
- argparse
- selenium
- webdriver-manager
- flask
- PySocks

# 🗣️ ஆதரிக்கப்படும் Wiki மொழிகள்
(எங்களுக்கு மொழிபெயர்ப்பாளர்கள் தேவை 😭)
(பின்வரும் மொழிகளைப் புதுப்பிக்க வேண்டியிருக்கலாம்)
- [x] ஆங்கிலம்
- [X] இத்தாலியம்
- [X] ஹீப்ரு
- [X] ஸ்பானியம்
- [X] பிரெஞ்சு
- [X] அரபு
- [X] ஜெர்மன்
- [X] இந்தி
- [X] ரஷ்யன்
- [X] போர்த்துகீசியம்
- [X] இந்தோனேசியம்
- [X] ஃபின்னிஷ்
- [X] பாரம்பரிய சீனம்
- [X] எளிமைப்படுத்தப்பட்ட சீனம்
- [X] ஜப்பானியம்
- [X] ஃபார்ஸி
- [X] துருக்கியம்
- [X] தமிழ்

# 🤖 AI பயன்பாடு
சமர்ப்பிக்கப்படும் pull request-களையும் பிழைத்திருத்தங்களையும் நாங்கள் விரும்புகிறோம்,
ஆனால் AI மூலம் செய்யப்படும் பிழைத்திருத்தங்களின் அளவைக் கட்டுப்படுத்த விரும்புகிறோம்.
Tookie-OSINT குறைந்தது 90% மனிதர்களால் உருவாக்கப்பட்டதாக இருக்க வேண்டும்.
எனவே pull request அனுப்பும்போது இதை நினைவில் கொள்ளவும்!
(இதனால் நீங்கள் PR சமர்ப்பிக்கக் கூடாது என்று பொருளல்ல)

# 📕 வரவிருக்கும் அம்சங்கள்
(இவை முதல் பங்களிப்பிற்குச் சிறந்த பணிகள் :D)
- [X] Scripting ஆதரவு
- [X] Tor தேடல்
- [X] WebUi (உள்ளூர் முடிவுப் பார்வையாளர்)
- [X] Webscraper
- [X] தரவு Webscraping
- [ ] தொலைபேசி எண் OSINT
- [ ] தனிப்பயன் செருகுநிரல்கள் (Plugins)
- [ ] மொழிபெயர்ப்புச் செயலாக்கம்
- [X] விரிவான அறிக்கைகள் (WebUI)
- [ ] மின்னஞ்சல் OSINT (beta நிலையில்)
- [x] CSV
- [X] மேலும் துல்லியமான முடிவுகள்
- [ ] கண்டறியப்பட்ட URL-களைத் தானாகத் திறத்தல்
- [X] கோப்பு மீட்டமைப்பு
- [X] Web Hooks (beta நிலையில்)
- [x] Headless பயன்முறை
- [x] தானியக்கம்
- [X] Threading

# 🍿 செயல்விளக்கம்
Tookie-osint-ஐப் பயன்படுத்தப் பலவகையான விருப்பத்தேர்வுகள் உள்ளன.
`-h` பயன்படுத்தினால் உதவிப் பட்டி தோன்றும்.

<img width="769" height="1032" alt="image" src="https://github.com/user-attachments/assets/9ed8b048-42b0-49e8-86ef-923e6a6d5851" />


# ⁉️ உதவி வேண்டுமா?
உதவிக்கு https://github.com/alfredredbird/tookie-osint/issues அல்லது WiKi-ஐப் பார்க்கவும்.
இன்னும் உதவி வேண்டுமா? தொடர்புத் தகவலும் Discord சேவையகமும் கீழே :D

# 🤔 நீங்கள் தேடும் இணையதளம் கிடைக்கவில்லையா?
அந்தத் தளத்தைக் குறிப்பிட்டு ஒரு pull request அல்லது பிழை அறிக்கை அனுப்புங்கள்; நாங்கள் சேர்க்கிறோம். :D

# 📗 தகவல்:

<table>
    <tr><th>Wiki</th><th>https://github.com/alfredredbird/tookie-osint/wiki</th></tr>
    <tr><th>வெளியீடுகள்</th><th>https://github.com/alfredredbird/tookie-osint/releases</th></tr>
    <tr><th>பங்களிப்பாளர்கள்</th><th>https://github.com/alfredredbird/tookie-osint/graphs/contributors</th></tr>
</table>

# 📙 கட்டுரைகள்
எங்கள் கருவியைப் பற்றிப் பல கட்டுரைகள் எழுதப்பட்டுள்ளன. தாராளமாகப் படித்துப் பாருங்கள் :D இந்தக் கட்டுரைகள் அவற்றின் உரிமையாளர்களுக்கே சொந்தம்.
<table>
    <tr><th>Sherlockeye</th><th>https://sherlockeye.io/blog/tookie-osint-what-it-is-how-it-works</th></tr>
    <tr><th>Habr</th><th>https://habr.com/ru/news/757502/</th></tr>
    <tr><th>Habr</th><th>https://habr.com/ru/amp/publications/769690/</th></tr>
    <tr><th>Speka Media</th><th>https://speka.media/rozrobniki-predstavili-alfred-vidkritu-utilitu-dlya-osint-pygwkp</th></tr>
    <tr><th>Sibnet</th><th>https://info.sibnet.ru/article/646445/</th></tr>
    <tr><th>Medevel</th><th>https://medevel.com/31-osint-tools/</th></tr>
    <tr><th>Medium</th><th>https://medium.com/age-of-awareness/osint-unleashed-the-5-best-tools-for-cyber-investigators-8ff08fe9a4ba</th></tr>
    <tr><th>Kali Linux Tutorials</th><th>https://kalilinuxtutorials.com/tookie-osint/</th></tr>
    <tr><th>JJ Gallego</th><th>https://medium.com/cyberscribers-exploring-cybersecurity/osint-for-nicknames-tookie-osint-1364a3c87acf</th></tr>
    <tr><th>Termux Commands</th><th>https://tools.termuxcommands.com/tookie-osint-in-termux-installation-and-usage-guide/</th></tr>
</table>

# 🌴 கிளைகள்
மேம்பாட்டிற்கான கிளைகள்
[முதன்மைக் கிளை](https://github.com/Alfredredbird/tookie-osint/)
[Debian அடிப்படையிலான விநியோகங்கள்](https://github.com/Alfredredbird/tookie-osint/tree/debianAndKali)
[GitHub Pages](https://github.com/Alfredredbird/tookie-osint/tree/gh-pages)
[Tookie-OSINT V1](https://github.com/Alfredredbird/tookie-osint/tree/tookie-osint-v1)
[மேம்பாடு](https://github.com/Alfredredbird/tookie-osint/tree/dev)

# 🎬 அதிகாரப்பூர்வப் பயிற்சிக் காணொளிகள்

- https://www.youtube.com/watch?v=crMN_SI7n40&t=2s
- https://www.youtube.com/watch?v=8ciMPAJMB2g
- V4 பயிற்சிக் காணொளி விரைவில்!

# 📘 தொடர்பு

- Twitter: https://twitter.com/alfredredbird1

# 🛠 பிற கருவிகள்

எங்கள் தொகுப்பில் உள்ள பிற கருவிகள்:
- Bibi-Bird (beta): https://github.com/alfredredbird/Bibi-Bird
- Open-Wrecks: https://github.com/Alfredredbird/Open-Wrecks


# 🤝 கூட்டாண்மை
tookie-osint திட்டத்துடன் கூட்டுச்சேர விரும்புகிறீர்களா? தயங்காமல் தொடர்பு கொள்ளுங்கள்.


கூட்டாளர்கள்:
- [X-OSINT](https://github.com/TermuxHackz/X-osint) ~ TermuxHackz
- [GHPM](https://github.com/smoke-wolf/GitHub-Package-Manager) ~ Smoke-Wolf
- [GXSUID](https://github.com/mrofcodyx/gxsuid) ~ mr_ofcodyx
- EliteGreyIT
