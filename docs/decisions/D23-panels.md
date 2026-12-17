# D23. Panels are whole cards

- **Status:** decided (dsnyder, 2026-12-13) and implemented in both apps.
- **Decision:** a panel that opens over a screen (a member's record, Give a role, Record cash or check, the PayPal sheet, confirmations) is a card with all four corners rounded and every edge on screen: 12px from the phone's edges, centred on a tablet or computer, at most 560px wide. Long content scrolls inside the card. No grab handle, since nothing is dragged.
- **Why:** the earlier bottom sheet ran off the bottom of the screen with an open edge. The owner read it as cut off, on phone and computer, and members would too. A whole card matches every other card in the apps.
- **Where it applies:** `.scrim` and `.sheet` in `members/index.html` and `sc/index.html` (keep the two the same).
