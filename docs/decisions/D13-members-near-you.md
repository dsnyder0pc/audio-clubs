# D13. "Members near you": more at each step, never less

- **Status:** decided (dsnyder, 2026-12-08) and built, with drive times, on the test site. The named finder is still subject to the A7 vote.

## What holds

- **The principle:** each step toward membership shows more about fellow members than the one before, never less. Paying dues or being welcomed never takes something away.
- **What we protect:** a member's name joined to where they live. A name plus a town is easy to look up in public property records, and the SC proposal promised members a drive time, not a location.

  | Who | Sees |
  | --- | --- |
  | Visitor (public Join page) | Up to 5 unnamed examples by city ("A member in Peoria enjoys ..."), plus a count for the wider area (`CLUB_REGION`). |
  | New member not yet welcomed (D19) | How many members within 30 minutes of their Arizona home share each interest they picked. No names. |
  | Welcomed member | The finder on the Members tab: every member at any distance, nearest first, with name, interests, a drive time and whatever each member chose to share. Never a city. |

- **Visitor examples:** a city is named only where 3 or more members live. Each example names one interest that 3 or more members share, with no repeated city and interest pair, and never a name, street, ZIP or contact detail. The choice stays the same all day, so the page doesn't change on every visit. The visitor's own location isn't guessed: the examples cover the club's whole area.
- **The finder:** a **Find a member** box (same label and place as the SC app's Membership tab) matches the start of any word of a name or nickname, searches everyone whatever the filters say, and filters in the page, so typing is never logged letter by letter. Behind **Filters**: Only your people (D28), how far you'll drive (under 30, 45 or 60 minutes; starts at 45 each visit, and tapping the chosen one again shows any distance), interests, and Only members in Arizona now. Members with no map point come last, without a drive time. A member with no address, or one not yet on the map, sees only the message about it and its button.
- **Drive times** are rounded up to 5 minutes, and to the half hour past 60 ("Under 2½ hours away"). Counts of 1 or 2 show as "1 or 2 members". Rounding happens on the server, never in the page.
- **How a drive time is made:**
  1. When an Arizona address is saved (joining, My Profile or an officer's edit), the server sends that address alone, with no name, email or number, to OpenStreetMap's Nominatim. Only a match to the house or its street counts. Unit parts and periods are left out first, and a miss is retried as one line of text. A timeout is "unchecked", and `geocode_members` tries again.
  2. An address the map can't place is always kept. The member is told it's saved and an officer will put it on the map. Officers see "Addresses to put on the map" on the SC Membership tab: they fix a typo with Edit, tap "Look it up again", or paste a map point from Google Maps. A point placed by hand (`home_manual`) must be in Arizona, is never replaced by a lookup, is dropped when the address changes, and is audit-logged.
  3. The map point is stored next to the address, with the same protection, and never sent to a browser or anyone else.
  4. Our own OSRM server works out drive times on OpenStreetMap's Arizona roads (`ops/build-map.sh`, `ops/osrm-car.lua`). Our car profile drives the full posted limit on freeways and highways and 80% on city streets. If OSRM is down, straight-line estimates stand in.
  5. Every call to an outside service goes through `util.pace`, which spaces calls across all of the site's processes (Nominatim and Census 1.1 s and 1 s, Gmail and PayPal 0.5 s).
- **Credit:** the Members tab says "Drive times use map data from OpenStreetMap contributors", as its license requires.

## Why

- **Never a city for named members:** a city says little (parts of Peoria are over 30 minutes apart) and gives away more than a drive time.
- **One interest per example, only a common one:** with a pair of interests, or a rare one, an example could be matched to a named member, revealing that member's city. Hiding examples from members wouldn't help, since anyone can sign out and see the public page.
- **Examples for visitors only:** signed in, a list of "A member in Glendale enjoys ..." lines gave nothing to act on and pushed what mattered down. Counts and the finder give more.
- **Any distance in the finder** (the President, 2026-12-12): members willing to make a long drive should be able to find each other.
- **"1 or 2 members":** an exact "1 member lives near you" beside "a few share Home Cinema" singled someone out.
- **Rounding on the server:** exact times could be used to work out where someone lives.
- **Freeways at the limit** (owner, 2026-12-13): OSRM's stock 80% made a 2 h 16 min drive to Tucson come out as 2 h 52 min. Arizona freeways run at the limit outside weekday rush hours, and members visit mostly on weekends.
- **Not guessing a visitor's location:** IP location is often wrong at city level (phones on cellular data, snowbirds away).

## Not chosen

- **The Census Bureau geocoder:** finds more (58 of 61) but refuses our server.
- **Google's Geocoding API:** its terms limit keeping its coordinates and using them with non-Google maps.
- **ZIP code centers:** the middle of 85383 is 18 minutes from a real house in it.
- **Blurring each map point:** rounding on the server does the job without the extra code.
- **Later, for the SC:** a "show my city" sharing choice, off by default like email and phone.

## Where it applies

`server/club/geo.py` (`home_status`, lookups); `nearby`, `finder` and `interest_counts` in `server/club/member_views/members.py`; map checks in `server/club/sc_views/membership.py`; `geocode_members`; `renderNearby` and the finder in `members/js/members.js`; `NearbyTests`, `DriveTimeTests`, `MapPointTests` and `PaceTests` in `server/club/tests/test_nearby.py` and `test_security.py`.
