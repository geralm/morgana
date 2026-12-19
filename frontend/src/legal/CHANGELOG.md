# What's new

## 0.1.5

### Fixed
- Receipts in colones (₡): amounts like "12,240" are read as twelve thousand two hundred forty when the receipt adds up to its printed total. If it doesn't, Morgana asks you instead of guessing.
- A barcode followed by a price no longer hides part of the price.
- A promotion line, such as "PROMO -1,750", counts as a discount on the product above it.
- A movement stops showing "to confirm" once you give the values its total needs. Quantities and unit prices still waiting show on their product line.
- The "total does not add up" question no longer repeats, and it closes by itself once the total adds up.
- Desktop app: feedback can be sent, and downloads (backups, Excel exports, documents) are saved in your Downloads folder with a note saying where.

### New
- Movements: show all of them, only those to confirm, or only the confirmed ones. A bar shows how complete each movement is.
- Dashboard: the total you have spent so far, under this month's figure. Spending with no category appears as "No category".
- Automatic mode: what Morgana did on its own is now one short line under its reply. Open it to review or undo.
- AI setup: once you paste your API key, the model we suggest is selected. You can still choose another one.
- Chat: rename the conversation, and files you send show as a card with their name, type and size.
- This list of changes.

## 0.1.0

- First desktop release for Windows and Mac (Apple silicon), with updates offered inside the app and a copy of your data kept before each update.
