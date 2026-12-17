# D12. Catch typos in home addresses

- **Status:** idea (dsnyder, 2026-12-08). The lookup half is built as part of D13; offering a corrected spelling isn't.

## What holds

- **The lookup** (D13): an Arizona address is placed on the map with OpenStreetMap's Nominatim, with unit numbers left out and a second, free-form try. An address the map can't place is kept and flagged for an officer to fix.
- **An address is for the club's records and drive times only:** the club sends nothing by postal mail.

## The rest of the idea

- When a member types a home address on Join or Profile, check it and offer a correction ("Did you mean 8742 W Calle Lejos, Peoria AZ 85383?"), never silently change it; the member's own text wins if they say so.
- A free service to check: the USPS address API (free with a developer account; check its limits and terms). The Census Bureau's geocoder refuses our server (D13).
- **Rules:** an address goes only to that service, over HTTPS, and nothing is kept there; the privacy page says so. A slow or failed lookup never blocks joining.
