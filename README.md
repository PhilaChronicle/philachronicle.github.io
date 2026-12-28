# PhilaChronicle Draft 5.3 — publishing package

Do not upload your original images, private manifest or any credential file to GitHub.
This package contains only the website template, approved branding, image and PDF processing
program and GitHub Actions workflow. It contains no archive rows or original images.

## Stage 1 — private export
1. Back up the Master Apps Script (V3.6). Replace it with the complete V3.7 file.
2. Save, reload Master, choose PhilaChronicle > Setup Special Cancellation Content.
   This creates About, How to Collect and News & Resources in the Special Cancellation
   spreadsheet, with private Images and PDFs folder links in J2 and K2 of each tab.
3. Populate A:H. Copy a file or folder link from the corresponding section folder
   into column E (images) or F (PDFs). Folder links include supported direct files;
   use individual file links for precise control. Add external public references
   in G. Only rows marked Yes in H are exported. Empty sections are hidden.
4. Choose PhilaChronicle > Refresh Website Data. Verify private publish-manifest.json
   exists in Website Preview Data. Keep archive-preview.json as before.
5. The existing V3.6 combined 15-minute runAutomaticSync36 trigger is retained.
   No reinstallation is needed if it is already enabled.

## Stage 2 — restricted access
Use a dedicated Google Cloud service account with the Drive API enabled. Do not grant
it broad project roles, domain-wide delegation, or access to the Master Sheet.
Share only publish-manifest.json, Special Cancellations, and About Page Images with
that service account email as Viewer. Do not use Anyone with the link.
Keep the service account JSON credential securely; do not send it in chat. Store it
only as the GitHub Actions secret DRIVE_SERVICE_ACCOUNT_JSON. The other secret
DRIVE_MANIFEST_ID is the private Drive file ID of publish-manifest.json, not a folder ID.
If a key is rotated, update the GitHub secret and revoke the old key. A read-only
service account can still read original images within the shared folders; sharing
only those folders limits its access. The new Website Content folders are inside
Special Cancellations, so its Viewer permission covers them. Remove access when publishing is discontinued.

## Stage 3 — GitHub Pages
Create a repository (public is supported on GitHub Free); upload the contents of
this package including the hidden .github directory. Do not add raw data or keys.
Set Settings > Pages > Source to GitHub Actions. Add the two repository Actions secrets.
Before running, approve the content in Google Sheets for public viewing. The website
does not require a sign-in and the noindex meta tag is not an access control.
Run the Publish PhilaChronicle workflow manually once on the default branch. Check
the build and deployment succeeded, then test the published site. Only configure
the real domain after verifying it. Remove the noindex tag in index.template.html
when you explicitly decide to allow search indexing.

## How updates work
Apps Script refreshes private data every 15 minutes. GitHub checks the private snapshot
on a separate 15-minute schedule (7, 22, 37 and 52 minutes past the hour, UTC). Timings
are best-effort and may be delayed; data may take up to two cycles plus build time
when both services run normally. A failed build does not deploy a partial site.
GitHub can disable inactive public-repository scheduled workflows after 60 days;
monitor workflow runs and re-enable when needed. Run manually for immediate publishing
after refreshing website data.

Only the explicit public fields and processed copies are included in the generated
site. Source file IDs and source manifests are not deployed. Private Google Drive/Docs
links in the About reference URL field are omitted. Images are resized (up to 1600px
on the longest side) and watermarked, with smaller thumbnails. Images are not
downloaded by visitors until needed. Original image files are never committed,
cached or uploaded as Pages artifacts. The build cache includes only watermarked
derivatives. Existing public copies can still be downloaded or screenshotted;
watermarks are deterrents, not DRM. Published records and text are public.

Category PDFs are explicitly approved for publication by marking the row Yes.
Only watermarked flattened viewing copies are deployed: each page is rasterized
at up to 1800 pixels on its longest edge. The copies are not text-searchable;
original links, attachments, text layers and metadata are not retained. Visitors
may still save or screenshot copies. Use only materials you have permission to
publish. The PDF input and output limits are 30 MB and the maximum is 60 pages;
locked PDFs are not accepted. If processing fails, the last deployed site remains
unchanged. PDFs are loaded only when selected.

Source docs:
https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site
https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
https://developers.google.com/workspace/drive/api/reference/rest/v3/files/get
