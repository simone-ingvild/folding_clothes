# Tutorial: second-opinion rating with Google Forms

Step by step, from the images on your computer to agreement statistics. Total time: about 20 minutes for you, plus about 10 minutes for each rater.

The image set is already made, so you start at step 1. Commands are run from the repo root (`~/folding_clothes`).

---

## Step 1 – Find the images to upload

Open the folder in the file manager:

```bash
xdg-open datamanagement/folding_evaluation/second_opinion/output/upload
```

You should see 51 files named like `01_LXAL.jpg`, `02_AEVT.jpg`, … These are the only files that go to Google.

> **Never upload `output/key.csv`.** It tells which image is which trial. Keep it on your computer.

## Step 2 – Upload the images to Google Drive

1. Go to <https://drive.google.com> and sign in.
2. Click **+ New** (top left) → **New folder**. Name it e.g. `Folding rating images` → **Create**.
3. Double-click the new folder to open it.
4. Drag all 51 images from the file manager into the browser window (or **+ New** → **File upload**, select all files with Ctrl+A → **Open**).
5. Wait until the upload box in the bottom right says the uploads are complete.

## Step 3 – Copy the folder ID

With the folder open, look at the address bar. It looks like:

```
https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz012345
```

The folder ID is the part after `/folders/` (here `1AbCdEfGhIjKlMnOpQrStUvWxYz012345`). Copy it; you need it in step 5. If there is a `?` after the ID, do not copy the `?` or anything after it.

## Step 4 – Open Google Apps Script

1. Go to <https://script.google.com> (same Google account).
2. Click **New project** (top left).
3. Click **Untitled project** at the top and rename it, e.g. `Folding rating form`.
4. In the editor you see a file `Code.gs` with `function myFunction() { }`. Select everything (Ctrl+A) and delete it.

## Step 5 – Paste the script and set the folder ID

1. Open `datamanagement/folding_evaluation/second_opinion/create_form.gs` in a text editor (or in VS Code), select all (Ctrl+A) and copy (Ctrl+C).
2. Paste it into the empty `Code.gs` in the browser (Ctrl+V).
3. Find this line near the top:
   ```js
   const FOLDER_ID = 'PASTE_DRIVE_FOLDER_ID_HERE';
   ```
   Replace `PASTE_DRIVE_FOLDER_ID_HERE` with your folder ID from step 3. Keep the quotes:
   ```js
   const FOLDER_ID = '1AbCdEfGhIjKlMnOpQrStUvWxYz012345';
   ```
4. Optional, in the lines below it:
   - `ASK_COMMENT = true` gives an optional comment box under each image. Set it to `false` for a shorter form.
   - `ASK_STEP_QUESTIONS = false` → set to `true` to also ask No / Partly / Yes for "right sleeve folded in", "right bottom corner folded" and "bottom folded up".
5. Save with Ctrl+S (or the disk icon).

## Step 6 – Run the script

1. In the toolbar, the function dropdown (next to **Run** and **Debug**) should show `createRatingForm`. If not, pick it.
2. Click **▷ Run**.
3. The first time, Google asks for permission:
   1. **Review permissions** → choose your Google account.
   2. You will likely see **"Google hasn't verified this app"**. That is normal for a script you wrote yourself and only run in your own account. Click **Advanced** → **Go to Folding rating form (unsafe)**.
   3. Google lists what the script may do (Forms, Drive, Sheets). Click **Allow**.
4. The script runs for about 1–2 minutes. The **Execution log** at the bottom shows progress and then ends with:
   ```
   Images: 51
   Send this link to the rater: https://docs.google.com/forms/d/e/.../viewform
   Edit the form:               https://docs.google.com/forms/d/.../edit
   Responses spreadsheet:       https://docs.google.com/spreadsheets/d/.../edit
   ```
5. Copy these three links somewhere safe (e.g. a text file next to `key.csv`).

> Run the script **only once**. Each run makes a new, separate form. If you ran it twice, delete the extra form and sheet in Google Drive.

## Step 7 – Check the form

1. Open the **Edit the form** link.
2. Top right: if there is a **Publish** button, click it so people can answer. If it says **Published**, you are done with this point.
3. Click the **eye icon** (Preview) and go through a few pages: each page should show one photo and a "Score: image XXXX" question with buttons 0 to 10.
4. Do a full test run yourself if you like. Afterwards remove your test answers: **Responses** tab → **⋮** (three dots) → **Delete all responses**.
5. Still in the **Responses** tab, make sure **Accepting responses** is switched on.

## Step 8 – Send the form

Send the **Send this link to the rater** link (from step 6) by email or chat. A short message you can use:

> Hi! Could you rate some photos of robot-folded T-shirts? It takes about 10 minutes. Start by typing your initials, then give each photo a score from 0 (not folded) to 10 (neatly folded). Please rate each photo on its own and don't go back to change earlier answers. Thanks!

Do not tell them which model is which or how you scored the trials. Several people can use the same link; their initials keep them apart.

## Step 9 – Download the answers

When the raters are done:

1. Open the **Responses spreadsheet** link (or in the form: **Responses** tab → **View in Sheets**).
2. Check there is one row per rater.
3. **File** → **Download** → **Comma-separated values (.csv)**. The file lands in `~/Downloads`, named like `T-shirt folding_ rate the result (responses) - Form responses 1.csv`.
4. Move and rename it so the raw data is kept with the project:

```bash
mv ~/Downloads/*"(responses)"*.csv datamanagement/folding_evaluation/second_opinion/output/responses_raw.csv
```

The Google Sheet stays as your online backup of the raw answers.

## Step 10 – Run the analysis

```bash
python3 datamanagement/folding_evaluation/second_opinion/import_ratings.py datamanagement/folding_evaluation/second_opinion/output/responses_raw.csv
```

It compares against `datamanagement/folding_evaluation/Results(Folding).csv` (use `--results other.csv` for another file). It prints Markdown tables you can paste into the report and writes `output/ratings_merged.csv`.

**Answers from an older form version.** If some people already answered the earlier 0–100 form, download that sheet too and give both files:

```bash
python3 datamanagement/folding_evaluation/second_opinion/import_ratings.py output/responses_old.csv output/responses_raw.csv
```

A rater with answers above 10 is recognised as 0–100 and converted to the nearest 0–10 value (e.g. 64 → 6, 45 → 5). The output says who was converted, and `ratings_merged.csv` keeps the original answer in `rating_raw`. For a sheet from the short-lived 1–10 version, run that file separately with `--scale 1-10` (1–10 cannot be told apart from 0–10 automatically).

## Step 11 – Read the results

| Column | What a good result looks like |
|---|---|
| Spearman vs your 0–6 total | ρ above about 0.6 with a small p: the rater ranks the folds like you do |
| Weighted κ (0–2) | 0.4–0.6 moderate, 0.6–0.8 substantial, above 0.8 almost perfect agreement |
| Repeat: mean abs. difference | Small (under about 1 point): the rater is consistent with themselves |
| Median rating, fold-up done vs not | Clearly higher for fold-up done: the rater sees what your fold-up score measures |

In the report, say that the rater was blind to model and trial, how many images and raters there were, and the 0–2 cut-offs used for κ (0–3 / 4–6 / 7–10 and 0–1 / 2–4 / 5–6).

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Set FOLDER_ID at the top of the script first.` | You did not replace `PASTE_DRIVE_FOLDER_ID_HERE` (step 5.3) or did not save |
| `No NN_CODE.jpg images found in the folder.` | Wrong folder ID, or the uploads were not finished. Check step 2–3 |
| `Exception: No item with the given ID could be found` or access denied | The folder ID is wrong or belongs to another Google account. Use the same account for Drive and Apps Script |
| The script stops after 6 minutes | Rare with 51 images. Delete the half-made form in Drive and run again |
| Rater says the form is closed | Form **Responses** tab → switch on **Accepting responses**, and check it is **Published** (step 7) |
| The import says `codes not in key` | The form was made from a different image set than `key.csv`. Use the key that belongs to the uploaded images |
| You need a fresh image set | Only if nobody has rated yet: `make_rating_set.py --force`, then repeat from step 2 with a new folder and form |
