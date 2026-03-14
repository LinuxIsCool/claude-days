---
name: day
description: Show everything that happened on a specific date. Usage: /day YYYY-MM-DD or /day yesterday
---

Show a specific day's summary. Accepts date argument.

## Steps

1. Parse the date argument:
   - YYYY-MM-DD: use directly
   - "yesterday": compute yesterday's date
   - "last tuesday", "march 10", etc.: compute the date
   - No argument: use today

2. Check if the day has events, run ingestion if not.

3. Query and display same format as /today but for the target date.
