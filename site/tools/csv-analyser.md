# Search Console CSV analyser

Choose a Search Console ZIP or CSV. Your file stays in this browser.

<details markdown="1"><summary>How to export</summary>

In Search Console open **Performance**, then **Search results**. Choose **Export** and **Download CSV**. You don't have to unpack the ZIP.

</details>

<div data-tool="analyser"><p class="note">This needs JavaScript. Without it you can run the same reports with the toolkit.</p></div>

## What you get

**A shortlist** you can download has the searches that get fewer clicks than their position should bring, the ones with no clicks and the ones just off page one. The
comparison is with your own site and not with an average of other people's.

**Your click rate by position** is worked out from the same file. **No clicks** lists every search without one and marks the ones where that's
unusual.

If you compare two dates in Search Console before you export then you also get what was lost and gained. You can add a second file instead.

## What an export can't do

Search Console puts searches, pages and days in separate files and stops at 1,000 rows. So it can't tell you which page a search leads to, and a small
search may be missing. For that you need the data by page, search and day, which the toolkit [pulls for you](../../docs/quick-start.md).

The [other tools](file-tools.md) each take one kind of file. [How the click rate is worked out](../../docs/ctr-by-position.md) has the detail.
