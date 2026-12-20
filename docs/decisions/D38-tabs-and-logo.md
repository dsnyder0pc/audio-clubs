# D38. Tab names, one Welcome tab, and the logo as the way between the website and the apps

- **Status:** built (owner, 2026-12-16, from testers' feedback); on the test site.

## What holds

- **Meetings, not My Card:** the Members app tab is **Meetings**, with the club card still first, because at the door that's what's needed. Its address is `#meetings`; `#card` still opens it, because Nginx sends scanned card codes (`/c/TOKEN`) there and old links use it.
- **The apps' names on screen: My club and Running the club** (owner, 2026-12-20, from a former President's feedback that "Members app", "Steering Committee app" and "club page" were confusing; structure unchanged, labels only). Every screen, email and website link says **My club** for the Members app and **Running the club** for the SC app; the website stays **Club website**. Page titles and the installed apps' full names read "My club, AZAVClub" and "Running the club, AZAVClub". The Home Screen labels stay "AZAVClub" and "AZAVClub SC", so icons members already have don't change under them. In code and these notes the apps keep their old names (Members app, SC app).
- **The name at the top right says where you are, and is the one place to install** (owner, 2026-12-20). The website and both apps show their own name at the top right (**Club website**, **My club**, **Running the club**), as a button with a small arrow; the Communications app's editing screens will do the same. It opens a panel with the name, one line on what it's for, and:
  - in an app: an **Install** button where Chrome or Edge offers to install; numbered Add to Home Screen steps on an iPhone or iPad (Share, which may be under ••• in iOS 26, Add to Home Screen, leave Open as Web App on, Add), then a note to sign in once more there with the emailed code; "You're using the installed app" when it runs from its icon; "already installed, open it from its icon" when this device has it; on a computer in Firefox, that Firefox can't install apps, so bookmark it or use Chrome or Edge; otherwise where the browser's own Install is. Running the club opened from inside the installed My club says to open it in Chrome first.
  - in an app, always: "This copy was updated on December 20", the page's own date, so the owner can tell whether a tester has the latest version.
  - on the website: how to bookmark it or put it on the Home Screen. The website's My club button is gone: the logo's panel and the Join the club and Members: sign in buttons on the home page cover it (owner, 2026-12-20).
  - The Install cards on Profile, Meetings and after joining, the iPhone tip on Meetings, and the Install cards on Running the club's Welcome and Settings tabs are gone. Welcome aboard keeps one line pointing to the name at the top right.
  - Built in `switch.js`, which the website and both apps load, so all three behave the same. Without it, the name stays hidden.
- **Zoom call, not Zoom chat**, in visible copy. The settings keep their names (`ZOOM_CHAT`, `ZOOM_CHAT_URL`) so the server's config doesn't change.
- **Membership in the SC app:** the SC app's roster tab is **Membership**; the Members app keeps Members (fellow members).
- **One Welcome tab in the SC app:** the door (check myself in, scan, find by name, someone new) first, then **Welcome calls** for welcome callers and officers, then the night's check-ins, which can run long. A greeter sees no welcome calls. Its id stays `door`; `#welcome` opens it too. An officer who is also the newsletter editor has five tabs and no More.
- **The logo goes somewhere:** in the website and both apps, the club's logo and name, top left, open **Where would you like to go?**: Club website, My club, and Running the club for someone with an SC role, with the current one marked "You're here." The Communications app may join later, for every member. On the website the logo is still a link to `/`, so it works without the script and for search engines.
  - The apps set `azav-sc` in localStorage when a signed-in person has an SC role, and clear it otherwise. It only decides whether to show a link; the SC app's server checks roles as always.
  - From inside the installed Members app, the SC link carries `?from=members-app`.
- **An installed app opened as a page doesn't ask to be installed:** each app notes on the device (`azav-installed-members`, `azav-installed-sc`) whenever it runs in its own window or is installed, and shows no install directions while the note is there. Chrome offering to install it again means it was uninstalled, so the offer clears the note.
- **No cards to switch apps:** the cards at the bottom of Profile ("Your Steering Committee work") and SC Settings ("Your own membership") were removed on 2026-12-17, once the President took to the logo (owner). The logo's panel is the only way between them.

## Why

- **Meetings:** "My Card" confused testers once the tab also held club meetings and the Zoom call. A tab is named for what it does.
- **Zoom call:** Zoom has a chat of its own, which is something else.
- **Membership:** with a Members tab in both apps, "which app?" stopped being obvious (D3). The distinction is subtle but matters.
- **One Welcome tab:** the Welcome calls tab didn't earn its place, and everything on it and on Door is about welcoming people, to a meeting or to the club.
- **The logo:** testers tapped it expecting a way "home", and nothing happened. With a website and up to three apps, "home" is a choice.
- **The install note:** Chrome can't tell a page that its app is installed, and the logo's panel opens apps as pages, so the Install card showed on a computer with both apps installed (owner, 2026-12-16).
- **Removing the switch cards:** a tester found them confusing next to the logo.

## Where it applies

`switch.js` (shared; the apps load it stamped with its hash by `tools/stamp.py`, the website by `server/club/website.py`) and `data-switch` on each logo; `showTab` in `members/js/core.js` and `sc/js/core.js`; `TABS`, `seesCalls` and `#calls-section` in the SC app; `installedHere` in `common/app.js`; `newsletter.letter` and the newsletter warning in `server/club/newsletter.py`. Browser check: tabs for each role, `#card`, and the panel for a visitor, a member and an SC member, on an Android phone.
