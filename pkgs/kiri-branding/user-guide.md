# kiriOS user guide

This guide is for people who use kiriOS at home, at school or at work, and for the person who
looks after the computers. You do not need the terminal for anything in this guide.

<!--
Notes for writers and translators (not shown to readers):
- Each section has a fixed id in a comment like this one: <!- - id: updates-mobile-data - ->.
  A translated guide (for example USER-GUIDE.rar.md for Cook Islands Māori) keeps the same ids
  and the same order, so the two files can be compared line by line.
- Words in **bold** are the exact words on the screen. When the program is translated, use the
  translated screen words from pkgs/kiri-update/po/ (the translation of kiri-update.pot), so the
  guide and the screen always match.
- The start-menu (GRUB) words stay in English on every computer, so keep them in English in
  every language, and explain them in the reader's language.
- Keep one idea per sentence. Do not use machine translation; a native speaker translates.
-->

## Contents

1. [Getting started](#1-getting-started)
2. [Everyday use](#2-everyday-use)
3. [Updates](#3-updates)
4. [Getting help](#4-getting-help)

---

## 1. Getting started
<!-- id: start -->

You need the kiriOS file (it ends in `.iso`, about 4.3 GB) and a USB stick of **8 GB or more**.
Everything on the stick will be deleted, so copy off anything you want to keep first.

### 1.1 Putting kiriOS on a USB stick
<!-- id: start-usb -->

**First, check the download is complete and not changed.** On Windows, open PowerShell in
the folder with the file and type `Get-FileHash .\kirios-*.iso` (then press Enter). The long code
it shows must be the same as the one on the kiriOS download page. If it is different, download
the file again.

**Then put it on the stick, with one of these free programs:**

- **balenaEtcher** (Windows, Mac, Linux): choose the kiriOS file, choose the stick, press **Flash**.
- **Rufus** (Windows): choose the stick and the kiriOS file, press **Start**. When Rufus asks,
  choose **Write in DD Image mode**.
- **Ventoy**: install Ventoy on the stick once, then just copy the kiriOS file onto it. Useful if
  you carry several systems on one stick.

### 1.2 Trying kiriOS and installing it
<!-- id: start-install -->

1. Put the stick in the computer and switch it on. Straight away, press the key that shows the
   **boot menu**: often **F12**, **F9** (HP), **F11** or **Esc**. Choose the USB stick.
   If the computer starts Windows instead, try again and press the key a few times.
2. Choose **kiriOS live / install**. After a minute or two the kiriOS desktop appears. You are
   now *trying* kiriOS: nothing on the computer has changed. Firefox and LibreOffice work.
3. To install, double-click **Install kiriOS** on the desktop. The installer **does not need the
   internet**: everything is on the stick, including the right graphics driver.
4. The Cook Islands time zone, English (New Zealand) and the keyboard are already chosen; change
   them if you are somewhere else. Choose **Erase disk** to replace everything on the computer
   (all files on it are deleted), type your name and a password, and press **Install**.
5. When it says **All done**, restart and take the stick out. The Welcome window opens the
   first time you sign in.

If the computer has Windows and you want to keep it, ask your IT person: the installer can
share the disk, but it needs care.

**Calm (no moving pictures).** On most computers the start menu of the stick also has
**kiriOS live / install, calm (no motion)**. Then the installer's pages stand still, and the
installed kiriOS shows a still start-up screen too. (On an older computer whose menu has no calm
line: select **kiriOS live / install**, press **Tab**, type a space and `kiri.calm=1`, and press
**Enter**. **kiriOS with speech** is calm as well.) To turn the still start-up screen on later, open Konsole and type
`sudo plymouth-set-default-theme -R kirios-calm` (`kirios` turns the moving one back on).

---

## 2. Everyday use
<!-- id: everyday -->

### 2.0 The Welcome window
<!-- id: welcome -->

**Welcome to kiriOS** is a window with big plain buttons for everyday jobs. You never need the
terminal for any of them.

#### The first time you sign in
<!-- id: welcome-first -->

The window opens by itself the first time each person signs in. It walks you through a few
short steps. Every step has a **Skip** button, and none of them uses the internet.

1. **Kia orana! Welcome to kiriOS.** Press **Start**, or **Skip, take me to the main page**.
2. **Is this right?** It shows your country, the time and how dates and money look. Press **Yes,
   this is right**, or **Change** to pick another country (see 2.8).
3. **Is this internet connection unlimited?** This step only shows when kiriOS cannot tell by
   itself. Choose **Unlimited data**, **Prepaid / pay per MB** or **I'm not sure**. kiriOS uses
   your answer to decide when it may download updates and apps (see 3.4).
4. **Your computer is ready.** A short list: the graphics driver, printing, safety copies and
   updates. If something needs you, a button next to it opens the right page. Press **Finish**.

After that, the window does not open by itself again. Open it any time from the start menu:
**Welcome to kiriOS**. If you want it to open every time you sign in, tick **Show this window
when I sign in** at the bottom of the window.

#### The main page
<!-- id: welcome-buttons -->

| Button | What it does | More |
|---|---|---|
| **Printer or scanner** | Opens the printer settings, the print jobs and scanning. **My printer isn't found** has simple steps and a link to your printer maker's support page | 2.3, 2.4 |
| **Get more apps** | OnlyOffice, apps for Teams and WhatsApp, and more. Shows the size before anything downloads | 2.1 |
| **Video calls** | Opens Zoom, Teams or Google Meet in Firefox, and tests your microphone and speakers | 2.5 |
| **Open a shared folder** | Opens a folder on another computer in your office | 2.7 |
| **A Windows drive won't open** | Help for drives used with Windows | 2.6 |
| **Graphics driver** | Checks that your computer uses the right graphics driver | 2.9 |
| **Country, time and money** | Changes your country, time zone and formats | 2.8 |
| **Updates and downloads** | The office update cache, a faster download server, and updates from or to a USB stick | 3.10–3.12 |

With the keyboard: **Alt+1** to **Alt+8** press these buttons in order (each button shows its
key), **Tab** moves between buttons, **Enter** presses one, and **Esc** goes back.

**Help** at the bottom opens this guide. It is on the computer, so it works without the
internet. **About kiriOS** shows the version.

#### For the administrator
<!-- id: welcome-admin -->

The bottom of the main page has buttons for the person who looks after the computer. They ask
for the administrator password:

- **Show all apps on Flathub**: normally kiriOS shows only apps whose maker Flathub has checked
  (verified). **Show all apps** also lists apps nobody has checked, for example Zoom. **Show
  only verified apps** turns it back. Close Discover and open it again to see the change.
- **Make this computer the office update cache…** (see 3.10).
- **Users**: add or change user accounts.
- **App permissions**: what each app from Flathub may use.

People who are not administrators can use the whole window too. When they press something that
changes the computer for everyone (an app, a driver, the country), kiriOS asks for an
administrator's password. If nobody types it, nothing is changed.

#### While you are trying kiriOS
<!-- id: welcome-live -->

When you start kiriOS from the USB stick to try it, the window does not open by itself. You
can open it from the start menu. It then says **You are trying kiriOS. Nothing you do here is
saved.** Printers, video calls, shared folders and Windows drives work. Installing apps and
drivers, the country page and the administrator buttons work only after you install kiriOS
with the **Install kiriOS** icon.

### 2.1 Getting more apps
<!-- id: everyday-apps -->

Open **Welcome to kiriOS** and press **Get more apps**. It offers a few popular apps:
OnlyOffice (opens Microsoft Office files well), Portal for Teams, ZapZap (WhatsApp) and more.
Each one shows how much it downloads before anything happens.

- Press **Install…**. kiriOS checks the size first (this uses a little data).
- On mobile data or a hotspot, or when kiriOS doesn't know whether the connection costs money,
  it asks **This connection may cost money** first. Press **Wait for a free connection** to
  download nothing now, or **Download anyway**.
- If you are not an administrator, the administrator password is asked for.
- You can keep working while it downloads. If the connection changes to one that costs money,
  the download stops and kiriOS asks again. What was already downloaded is kept.

All apps come from Flathub. Zoom is in the list only when the administrator chose **Show all
apps** (see 2.0, "For the administrator"). For any other app, press **Open Discover**. Discover does not check
whether you are on mobile data, so look at the size before you install there.

Portal for Teams and ZapZap are not made by Microsoft or Meta. Zoom works best in Firefox (see
2.5).

### 2.2 USB sticks, phones and other drives
<!-- id: everyday-drives -->

Plug in a USB stick, SD card, phone or external disk and it opens by itself: a small message
appears at the bottom right, and the drive shows in the **Dolphin** file manager on the left.
Apps from **Discover** can see it too.

Before you pull a stick out, click the small arrow next to it in Dolphin (**Safely remove**)
and wait for the message. Pulling it out while files are copying can lose them.

Phones: unlock the phone and choose **File transfer** on the phone when it asks.

### 2.3 Printing
<!-- id: everyday-printing -->

Most printers appear by themselves: on the network, or when you plug them in with USB. You don't
need a driver disc. Try printing first.

If your printer is not there: **Welcome to kiriOS**, **Printer or scanner**, **My printer isn't
found**. It shows what to check, a **Look again** button, and a link to your printer maker's
support page. kiriOS never downloads or installs printer drivers from a website by itself.

### 2.4 Scanning
<!-- id: everyday-scanning -->

**Welcome to kiriOS**, **Printer or scanner**, **Scan a page**. Most scanners in printers that
are on the network or plugged in with USB are found without a driver. Put the page in, press
**Scan**, then **Save** (choose PDF for documents). If the scanner is not found, it is usually
one of the models listed in "My printer isn't found": ask your IT person.

### 2.5 Video calls
<!-- id: everyday-calls -->

Zoom, Microsoft Teams and Google Meet work in Firefox. Open the meeting link from your email or
calendar and choose **Join from your browser**. Nothing needs to be installed.

**Welcome to kiriOS**, **Video calls** has buttons that open Zoom, Teams and Meet in Firefox,
and **Test my microphone and speakers**. If you prefer an app, unofficial apps for Teams
(Portal for Teams) and WhatsApp (ZapZap) are in **Get more apps**.

### 2.6 A Windows drive won't open
<!-- id: windows-drives -->

A disk or USB drive that was used with Windows sometimes opens only for reading, or not at all.
This happens when Windows did not shut down fully. Windows 10 and 11 do this by themselves with
**Fast Startup**, and also when Windows was put to sleep or hibernated. Writing to such a drive
could damage the files Windows still has open, so kiriOS does not.

**To read and copy your files now:** open **Welcome to kiriOS**, press **A Windows drive won't
open**, then **Open** next to the drive. If kiriOS says **Windows is still holding this drive**,
press **Open it to read and copy files**. You can read and copy files, but not change them.

**To use the drive normally again:**

1. Start the computer with Windows (or plug the drive into the Windows computer).
2. Hold the **Shift** key while you click **Shut down**. Windows now shuts down fully.
3. Start kiriOS again. The drive opens normally.

**To stop it happening again**, turn off Fast Startup in Windows:

1. In Windows, open **Control Panel**, then **Power Options**.
2. Click **Choose what the power buttons do**.
3. Click **Change settings that are currently unavailable**.
4. Untick **Turn on fast startup (recommended)** and press **Save changes**.

kiriOS never forces a Windows drive open and never "repairs" it. If even reading does not work,
press **Show details** and show it to the person who looks after your computers.

### 2.7 Opening a shared folder
<!-- id: everyday-shares -->

Open **Welcome to kiriOS**, press **Open a shared folder**, type the address your IT person gave
you (for example `\\office-pc\documents`) and press **Open**. The folder opens in Dolphin, the
file manager. You may be asked for a user name and password; tick **Remember** to save them
safely. In Dolphin, right-click the folder and choose **Add to Places** to find it again.

**Look for shared folders on this network** shows the computers that share folders. Some
networks don't show them; then type the address.

### 2.8 Country, time zone and formats
<!-- id: everyday-country -->

kiriOS starts with Cook Islands settings: Rarotonga time, New Zealand dollars and dates, A4
paper. To change them, open **Welcome to kiriOS** and press **Country, time and money**. Choose
your country (and the time zone, if your country has more than one), check the preview, and
press **Use these settings**. This changes the clock and the standard formats for everyone on
the computer, so the administrator password is asked for. Dates and money look new after you
sign out and in again. If you chose your own formats in System Settings before, they stay as
they are.

For New Caledonia, French Polynesia and Wallis and Futuna, dates, numbers and money are in
French and the desktop stays in English. Choose **Use French for everything** if you also want
the desktop and the apps in French.

The language of the desktop does not change for other countries. Cook Islands Māori is planned
for later, when a native speaker has translated kiriOS.

### 2.9 The graphics driver
<!-- id: everyday-graphics -->

Most computers need nothing extra. Some NVIDIA graphics cards work better with NVIDIA's driver.
Open **Welcome to kiriOS** and press **Graphics driver**. It shows your graphics card and whether
the right driver is in use. If a better one is available, it shows the download size; press
**Install the better driver…**. Laptops must be plugged in or charged above half. Restart the
computer afterwards.

Graphics settings app: computers with a modern NVIDIA card get **NVIDIA Settings**, and computers
with AMD graphics get **LACT** (fan, power and clock settings). You find them in the start menu, or
press **Open NVIDIA Settings** or **Open LACT** on the **Graphics driver** page. Intel graphics have
no settings app of their own: **Info Center** (start menu) shows the details under **Graphics**.
Older NVIDIA cards (GTX 900/1000 series) have no settings app in kiriOS.

### 2.10 Games
<!-- id: everyday-games -->

**Steam** is already installed. You find it in the start menu under **Games**. The first time you
open it, Steam downloads its own updates (about 300 MB) and asks you to sign in or make a Steam
account. Many Windows games work through Steam's "Proton"; Steam's store shows which ones.

Games are large: one game is often 10 to 100 GB. Don't download games on mobile data or a prepaid
hotspot. Wait for a free or unlimited connection. Steam does not know when you are on mobile data.

Game controllers (Xbox, PlayStation, Steam controllers) work when you plug them in. If your
computer has an NVIDIA graphics card, use **Graphics driver** in the Welcome window first (see 2.9).
**GameMode** is built in: games that support it get the full speed of your computer while they run.

If videos in the Steam store stutter: in Steam open **Steam > Settings > Interface**, switch on
**Enable GPU accelerated rendering in web views** and **Enable hardware video decoding, if
supported**, then restart Steam. Steam keeps these settings per user and switches them off at
first, so each person does this once.

### 2.11 The weather on the panel
<!-- id: everyday-weather -->

The weather next to the clock shows Rarotonga (forecast from the BBC). It needs the internet and
uses very little data (a few kilobytes an hour).

To choose another place, right-click the weather and press **Configure Weather Report…**, then
search for a town. Towns in Samoa, Tonga, Fiji, Vanuatu and other Pacific countries are found
(for example **Apia**, **Suva**, **Nuku'alofa**, **Port Vila**). **Places in the Cook Islands
are not found:** the weather services KDE uses do not list them (only the whole country, which the
search hides). So keep the Rarotonga weather that kiriOS sets up.

If you removed the weather or changed its place and want Rarotonga back: open **System Settings >
Colours & Themes > Global Theme**, choose **kiriOS** and press **Apply**. In the window that
opens, tick **Desktop and window layout** and press **Apply** again. This also puts the panel back the way kiriOS started (your own panel changes are
lost; files are not touched).

### 2.12 Typing Māori vowels with macrons (ā ē ī ō ū)
<!-- id: everyday-macrons -->

kiriOS has two keyboards: English (US) and the Māori keyboard (macrons). The keyboard in use
shows as small letters at the bottom right of the screen (**us** or **mao**).

1. Switch to the Māori keyboard (macrons): press **Win+Space** (the Windows key and the space
   bar), or click **us**.
2. Hold the **right Alt key** (next to the space bar) and press the vowel. For example, right Alt
   and **a** types **ā**. Hold Shift as well for a capital letter (**Ā**).
3. Press **Win+Space** again to go back to English (US).

All other keys type the same on both keyboards.

---

## 3. Updates
<!-- id: updates -->

Updates make your computer safer and fix problems. kiriOS has its own program for this,
called **Updates**. You find it in the start menu. A small icon also appears in the panel at the
bottom of the screen when something needs your attention.

### 3.1 kiriOS always asks first
<!-- id: updates-ask-first -->

- kiriOS never downloads updates without asking you.
- It always shows the size first, so you know how much data it will use.
- It checks for updates by itself about once a week, but only on an internet connection that
  you have marked as unlimited.
- On mobile data, a hotspot or a prepaid connection it never checks or downloads by itself.

When updates are ready, you see a message like this:

> **Updates are ready**
> 37 updates, about 450 MB to download. Click to see them.

Click the message, or open **Updates** from the start menu.

### 3.2 Checking for updates yourself
<!-- id: updates-check -->

1. Open **Updates**.
2. Press **Check now**.

Checking uses about 10 MB of data. If there are no updates, you see **Your computer is up to
date**. The window also shows when the last check was, and how much data updates used this
month.

If updates have not been checked for two weeks, kiriOS reminds you. The reminder itself uses no
data.

### 3.3 The updates page
<!-- id: updates-page -->

The updates page has two tick boxes:

- **System updates**: kiriOS itself, its programs and its security fixes. These always go
  together, all or nothing. This keeps the computer working properly.
- **App updates**: the apps you added from Discover (Flathub). You can untick these.

Next to each box you see the size, for example **about 412 MB**. App sizes say **up to**,
because the real download is often smaller. Some updates say **Needs a restart (new Linux
kernel)**. This means you restart the computer when the update is finished.

At the bottom you see the total, for example **Total download: about 450 MB.**

Press **What will change?** to see the list of programs, their old and new versions and their
sizes.

Then choose:

- **Download and install**: download now and install straight away.
- **Download only**: download now, install later (see 3.5).
- **Not now**: do nothing. Nothing is downloaded.

If the list is a few days old, kiriOS says **This list is from** (a day). **Check again (about
10 MB)?** Press **Check again** to get a new list.

### 3.4 Mobile data, hotspots and prepaid internet
<!-- id: updates-mobile-data -->

Data costs money on many connections in the Pacific. kiriOS is careful with it.

**The first time you use a connection**, kiriOS may ask:

> **Is this internet connection unlimited?**

- Press **Unlimited data** if this connection has no data limit, for example the office or
  school internet with an unlimited plan.
- Press **Prepaid / pay per MB** for mobile data, a phone hotspot, a pocket Wi-Fi, or a
  prepaid 4G router. kiriOS then never downloads updates on this connection without asking.

You can change the answer later in **Settings** (see 3.13). Anyone using the computer can
answer this question. It needs no password.

**On a connection that costs money**, kiriOS warns you before it uses data:

> **This connection may cost money**
> You are on mobile data or a hotspot. Downloading 450 MB could cost money.

- **Download anyway** downloads now.
- **Wait for a free connection** downloads nothing. Do the update later on an unlimited
  connection.

If kiriOS does not know yet whether the connection costs money, the warning says so. It treats
the connection like mobile data until you answer.

**If you change connection during a download**, for example from the office Wi-Fi to your
phone, kiriOS stops the download and asks:

> **Download paused**

- **Continue on this connection** goes on, on the new connection.
- **Wait** stops for now. What was downloaded is kept.

**Stopping a download.** You can press **Stop** at any time while updates download. Nothing on
your computer is changed. What was downloaded is kept for next time, so you do not pay for it
twice.

### 3.5 Download now, install later
<!-- id: updates-download-later -->

This is useful when you have good internet now, but no time to install.

1. On the updates page, press **Download only**.
2. Wait for the download to finish. You can keep working.
3. You see **The updates are downloaded**. Nothing on your computer was changed yet.
4. Later, when it suits you, open **Updates** and press **Install now**.

Installing needs no internet. You can install at home, on a boat, or on an outer island.

### 3.6 Installing updates
<!-- id: updates-install -->

Before installing, kiriOS shows **Ready to install**:

- Installing takes about 10–30 minutes.
- Keep the computer switched on and do not close the lid.
- A laptop needs the charger, or more than 50 % battery. If the battery is too low, kiriOS
  says **Please plug in the charger** and waits.
- If the disk is too full, kiriOS says **There is not enough free space** and offers **Free up
  space** (see 3.12).

Press **Install now**. kiriOS first makes a **safety copy** of the computer as it is now. Then
it installs the updates. You see **Installing updates** and **Do not switch off the computer.**
You can close the window. The update carries on.

When it is finished you see **All updates are installed**. If the update needs a restart, save
your work and press **Restart now**. You can also press **Later** and restart at the end of the
day.

**Who can install?** The first person set up on the computer (the administrator) can install
updates without a password. Other people need the administrator password, unless the
administrator allows everyone to install in **Settings**.

**Computers without safety copies.** A few computers were installed without safety copies.
kiriOS warns: **This computer has no safety copies**. On these computers only the
administrator can install updates, and only with the charger plugged in.

### 3.7 Arch Linux news
<!-- id: updates-hold -->

kiriOS is built on Arch Linux, and system updates come straight from Arch. Updates are never held
back. When the updates page shows a line such as

> **Arch Linux news: …**

it is the newest announcement from Arch Linux. Most news does not need you to do anything. If it
says "manual intervention", ask your IT person before installing the system update. **Read the
news** opens the Arch Linux news page. On mobile data kiriOS does not fetch the news, to save data.

kiriOS's own programs (Updates, Welcome, the settings) are not updated over the internet. They
change when you install a newer kiriOS, or when your IT person brings a kiriOS update on a USB stick.

### 3.8 If the power goes off during an update
<!-- id: updates-power-cut -->

Power cuts happen. kiriOS is made for them. Before every update it makes a safety copy of the
computer. Your documents are never part of the update, so they are safe.

**What you see when the power comes back**

1. Switch the computer on as normal. Do not press any keys.
2. The start menu appears. The first line is already chosen:
   **kiriOS safety copy (from before the update)**
3. After about 10 seconds the computer starts this safety copy by itself.
4. The **Updates** window opens with **Your computer started from the safety copy**. The
   computer is running as it was before the update. Your documents are fine.
5. Press **Repair and restart (recommended)**. No password is needed. The computer is put back
   to how it was before the update. Then you see **The computer needs to restart** and **The
   computer restarts in 30 seconds.** Save your work, then press **Restart now** (or wait).
   **Cancel** keeps working; the computer then asks you to restart until you do.
6. After the restart you see **Your computer is repaired**. **The update can be finished now with
   no download.**
7. Press **Finish the update**. The updates page opens and shows nothing left to download.
   Press **Install now**. No internet is needed, because the files are already on the computer.

If you press **Not now** in step 5, you can keep working for a while. But until you repair,
changes to programs and settings (for example new Wi-Fi passwords) are not kept. Documents are
kept. Repair soon.

**If you see an error message instead**

The start menu also has the normal line, **kiriOS Linux, with Linux linux-lts**. If you choose
this normal line by hand during a power cut, the computer may not be able to start it. This
happens when the power went off while the update was changing the Linux kernel. You then see a
message like this:

```
error: ... file `/@/boot/vmlinuz-linux-lts' not found.
error: ... you need to load the kernel first.
Press any key to continue...
```

This is not dangerous. Press any key. The start menu comes back, with the first line,
**kiriOS safety copy (from before the update)**, already chosen. Press Enter. The computer starts
the safety copy. Then follow steps 4 to 7 above.

The **Ready to install** page says the same in one line: if it shows an error after a power cut,
press any key, because the safety copy is already chosen in the menu.

**If the normal kiriOS starts after an interrupted update**

Sometimes the normal kiriOS starts. Then the **Updates** window says **The last update did not
finish**. Press **Put it back (recommended)**. The computer goes back to how it was before the
update and restarts. Then finish the update as in steps 6 and 7.

**If the update did not finish properly**

Very rarely, an update installs but a check afterwards fails. You then see **The update did not
finish properly. Do not restart yet.** Press **Put it back (recommended)**. If the computer
restarts before you choose, it starts the safety copy by itself.

**If you see "The update is almost finished"**

All updates were installed, but kiriOS still has to do the last steps. Plug in the charger and
press **Finish the update**.

### 3.9 Going back to before an update (Undo)
<!-- id: updates-undo -->

If something stopped working after an update, you can go back to how the computer was before
that update. Your documents are kept.

1. Open **Updates**.
2. Press **Undo an update**.
3. Choose the update from the list, for example **Update of** (a day and time).
4. Press **Undo this update**.
5. Type the administrator password. Going back can bring back old security problems, so it
   needs the password.
6. You see **The computer needs to restart**. Save your work and press **Restart now**, or wait
   30 seconds. After the restart you see **kiriOS was put back**.

kiriOS keeps the safety copies of the last few updates (up to 5). Install updates again later,
when the problem is fixed.

**Older versions in the start menu.** The start menu also has a list called **kiriOS safety
copies**. If you start one of these by hand, you see **You started an older version of
kiriOS**. Changes you make there are not kept. To keep using that version, press **Restart
normally**, then open **Updates** and use **Undo an update**.

### 3.10 Office or school update cache
<!-- id: updates-office-cache -->

In an office or school, one computer can keep the updates it downloads. The other computers then
get them over the local network instead of the internet. This saves a lot of data.

**On the other computers there is nothing to do.** They find the office update cache by
themselves. Each computer still uses a small amount of internet (about 10 MB) to check for
updates. App updates always come from the internet.

**To make one computer the office update cache** (the person who looks after the computers does
this):

1. Choose a computer that is usually switched on and connected to the office network.
2. Open **Updates**, then **Settings**, then **Office update cache**.
3. Under **Share updates with other computers**, tick **This computer is the office update
   cache, on this connection:** and choose the office network.
4. Tick **This office's internet is unlimited** only if the office internet has no data limit.
5. Press **Save** and type the administrator password.

Only computers on this network can use it. It stops by itself while this computer is on mobile
data or a hotspot. The firewall must be switched on.

**Choosing where a computer gets updates.** Under **This computer gets updates from:** you can
choose **An office update cache, found automatically** (normal), **The internet only**, or **The
office update cache at this address:** with an address from IT support. Press **Test** to try
the address, then **Save**.

If the cache ever gives damaged files, kiriOS downloads those files from the internet instead
and does not use the cache until the next day. The window then says **The office update cache
gave damaged files today.**

### 3.11 Update from a USB stick
<!-- id: updates-usb -->

A computer with no internet, for example on an outer island, can get its system updates from a
USB stick. This works best when the computers have the same programs, as in an office or a
school.

**Making the stick** (on a computer that is up to date and has internet):

1. Install all updates on this computer first. If it still has updates waiting, kiriOS says
   **Update this computer first.**
2. Plug in a USB stick with enough free space. Nothing on the stick is deleted.
3. Open **Updates** and press **Make an update USB stick**.
4. Choose the stick. kiriOS shows how much space is needed, for example **This needs 1.3 GB.
   The stick has 14 GB free.**
5. Press **Make the stick**. Do not remove the stick while it copies.
6. When you see **The USB stick is ready. You can remove it now.**, remove the stick.

**Using the stick** (on the computer without internet):

1. Plug in the stick.
2. Open **Updates** and press **Update from a USB stick**.
3. Choose the stick and press **Update from this stick**.
4. Type the administrator password. Nothing is installed yet. kiriOS checks the updates and
   copies them to the computer.
5. When you see **You can remove the stick now**, remove it.
6. Press **See the updates**, then **Install now**. No internet is needed. Installing works as in
   3.6, with the safety copy first.

If something is missing, kiriOS says **This USB stick is not complete** and changes nothing.
Make the stick again on a computer that has the same programs. If the computer is already newer
than the stick, kiriOS says **This USB stick is older than this computer**.

App updates (from Discover) are not on the stick. They update the next time the computer has
internet.

When you plug in a stick that has kiriOS updates on it, the **Updates** icon appears next to the
clock with **Updates found on this USB stick**. Click it to open **Update from a USB stick**.
Nothing is copied or installed until you choose to. A stick you made on this computer, or one you
have already looked at, is not offered again.

**For IT staff: the same steps with commands.** The **Updates** window is the supported way. If
you need a terminal (for example over remote help), these are the same programs the window uses;
each asks for the administrator password, and nothing else is supported:

1. Plug in the stick and open it once in Dolphin, so it is mounted under
   `/run/media/<your user name>/<stick name>/`.
2. Check and copy the updates (nothing is installed yet):
   `pkexec /usr/lib/kiri-update/kiri-update-admin usb-import /run/media/<your user name>/<stick name>/kiriOS-updates`
   The answer is one line. `"code": "ok"` means the updates were copied and the stick can be
   removed; any other code means nothing was changed.
3. Install them (with the safety copy first, as in 3.6):
   `pkexec /usr/lib/kiri-update/kiri-update-admin start-install system`
   Then follow it in the **Updates** window, or with `journalctl -fu kiri-update-install.service`.

**Making** the stick has no command: use **Make an update USB stick** in the **Updates**
window.

### 3.12 Freeing space
<!-- id: updates-free-space -->

Updates need free space on the disk. If there is not enough, kiriOS says **There is not enough
free space** and offers **Free up space**. You can also open **Updates** and press **Free up
space** yourself. The page shows how much space is free now.

- **Remove older downloaded files**: removes old update files. kiriOS keeps the two newest
  versions of each program, and anything not installed yet, so you do not pay for those
  downloads again.
- **Remove older safety copies**: removes the safety copies of older updates. The two newest are
  kept. **These can't be brought back.** After this you can no longer undo those older updates.

Both need the administrator password.

### 3.13 Update settings
<!-- id: updates-settings -->

Open **Updates**, then **Settings**. Changing these needs the administrator password.

- **Check for updates:** **Once a week** (normal), **Every day**, or **Only when I click "Check
  now"**. kiriOS never checks by itself on mobile data or hotspots.
- **This connection:** **Unlimited** or **Prepaid / pay per MB**. This answer needs no password.
- **Include app updates**: update Discover apps together with the system.
- **Very slow internet: download one file at a time**: tick this on very poor connections. Less
  is lost if the connection or the power goes off.
- **People without the administrator password may install updates**.

Press **Save changes**.

From **Settings** you also reach **Office update cache** (see 3.10) and **Find a faster download
server**. That button tries a few download servers near the Pacific (New Zealand, Australia,
Singapore and the US west coast) and uses the fastest. It uses about 1 MB, and only works on a
connection marked as unlimited.

### 3.14 Trying kiriOS from the USB stick
<!-- id: updates-live -->

When you try kiriOS from the installer USB stick, updates are not available. Install kiriOS
first, then update.

---

## 4. Getting help
<!-- id: help -->

This guide is on your computer: **Welcome to kiriOS**, **Help**, **Open the kiriOS guide**. It
opens without the internet. **Plasma basics** there is a short tour of the desktop.

Many messages in **Updates** have a button **Details for IT support**. Show that page to the
person who looks after the computer.

**If something goes wrong:**

- **The computer won't start after an update:** wait 10 seconds; kiriOS starts the safety copy
  by itself (see 3.8).
- **A printer or scanner isn't found:** Welcome to kiriOS, **Set up a printer**, then
  **My printer isn't found** (see 2.3).
- **No sound, no Wi-Fi, or the screen looks wrong:** Welcome to kiriOS, **Check my graphics
  driver**, and restart. Then ask your IT person, and give them the page **Details for IT support**.

IT staff: report problems with the machine's make and model, what you did, and the
**Details for IT support** text.
