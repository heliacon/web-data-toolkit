# Search Console CSV analyser

Choose a Search Console ZIP or CSV. Your file stays in this browser.

<details markdown="1"><summary>How to export</summary>

In Search Console open **Performance**, then **Search results**. Choose **Export** and **Download CSV**. You don't have to unpack the ZIP.

</details>

<div data-tool="analyser"><p class="note">This needs JavaScript. Without it you can run the same reports with the toolkit.</p></div>

## What you get

**A shortlist** you can download has the searches that get fewer clicks than their position should bring, the ones with no clicks where yours would normally bring 3 or more and the ones just off page one. The
comparison is with your own site and not with an average of other people's.

**Your click rate by position** is worked out from the same file. **No clicks** lists every search without one and flags the ones where that's
unusual. A ZIP has your pages too, so you can switch between queries and pages. If you fill in your brand, searches for it are left out.

If you compare two dates in Search Console before you export then you also get what was lost and gained. You can add a second file instead.
The page names the files it uses. A file that has two periods of its own doesn't use the second one.

If you change the headings of a comparison, name the same two periods for every number, such as `Current clicks`, `Previous clicks`, `Current impressions` and `Previous impressions`. The order of the columns makes no difference.

## What an export can't do

It stops at 1,000 rows and can't tell you which page a search leads to. The toolkit [pulls that data for you](../../docs/quick-start.md).

The [other tools](file-tools.md) each take one kind of file. [How the click rate is worked out](../../docs/ctr-by-position.md) has the detail.
