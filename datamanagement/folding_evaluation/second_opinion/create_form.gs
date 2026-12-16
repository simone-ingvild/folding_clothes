/**
 * Builds the blinded "second opinion" Google Form from the images in a Drive folder.
 *
 * 1. Upload the files from output/upload/ (NOT key.csv) to a new Google Drive folder.
 * 2. Open the folder; copy its ID from the URL (the part after /folders/).
 * 3. Go to https://script.google.com -> New project, paste this whole file,
 *    set FOLDER_ID below, choose the function createRatingForm and press Run.
 *    Allow the requested permissions (Forms, Drive, Sheets in your own account).
 * 4. The log (View -> Logs / Execution log) prints the link to send and the edit link.
 *
 * Images are shown in file-name order (01_..., 02_...), which is the random
 * order made by make_rating_set.py. One image per page, so the image and its
 * question always stay together.
 */

const FOLDER_ID = 'PASTE_DRIVE_FOLDER_ID_HERE';
const FORM_TITLE = 'T-shirt folding: rate the result';
const ASK_COMMENT = true;          // optional comment box per image
const ASK_STEP_QUESTIONS = false;  // extra no/partly/yes grid per image (see README)

const DESCRIPTION = [
  'Each page shows a photo taken at the end of a robot folding attempt, seen from above.',
  'Rate how well the T-shirt is folded on a scale from 0 to 10:',
  '  0 = not folded at all (shirt still flat or crumpled)',
  '  5 = partly folded (some folds made, but clearly unfinished or messy)',
  ' 10 = neatly folded, as a person would fold it',
  '',
  'The robot arm may be visible or cover part of the shirt; judge the shirt as well as you can.',
  'Please rate every image on its own and do not go back to change earlier answers.',
  'It takes about 10 minutes.'
].join('\n');

function createRatingForm() {
  if (FOLDER_ID.indexOf('PASTE') === 0) throw new Error('Set FOLDER_ID at the top of the script first.');

  const files = [];
  const it = DriveApp.getFolderById(FOLDER_ID).getFiles();
  while (it.hasNext()) {
    const f = it.next();
    if (/^\d+_[A-Z0-9]{4}\.jpe?g$/i.test(f.getName())) files.push(f);
  }
  if (files.length === 0) throw new Error('No NN_CODE.jpg images found in the folder.');
  files.sort((a, b) => a.getName().localeCompare(b.getName(), 'en', {numeric: true}));

  const form = FormApp.create(FORM_TITLE);
  form.setDescription(DESCRIPTION)
      .setProgressBar(true)
      .setShuffleQuestions(false)
      .setCollectEmail(false)
      .setAllowResponseEdits(false)
      .setConfirmationMessage('Thank you! Your ratings have been saved.');

  form.addTextItem()
      .setTitle('Your name or initials')
      .setHelpText('Only used to tell raters apart.')
      .setRequired(true);

  files.forEach((file, i) => {
    const code = file.getName().match(/^\d+_([A-Z0-9]{4})/i)[1].toUpperCase();
    const n = i + 1;
    form.addPageBreakItem().setTitle('Image ' + n + ' of ' + files.length);
    form.addImageItem().setImage(file.getBlob()).setTitle('Image ' + n);
    form.addScaleItem()
        .setTitle('Score: image ' + code)
        .setHelpText('0 = not folded, 5 = partly folded, 10 = neatly folded')
        .setBounds(0, 10)
        .setLabels('Not folded', 'Neatly folded')
        .setRequired(true);
    if (ASK_STEP_QUESTIONS) {
      form.addGridItem()
          .setTitle('Visible folds: image ' + code)
          .setRows(['Right sleeve folded in', 'Right bottom corner folded', 'Bottom folded up'])
          .setColumns(['No', 'Partly', 'Yes'])
          .setRequired(true);
    }
    if (ASK_COMMENT) {
      form.addTextItem().setTitle('Comment: image ' + code + ' (optional)');
    }
  });

  const sheet = SpreadsheetApp.create(FORM_TITLE + ' (responses)');
  form.setDestination(FormApp.DestinationType.SPREADSHEET, sheet.getId());

  if (typeof form.setPublished === 'function') form.setPublished(true);

  Logger.log('Images: ' + files.length);
  Logger.log('Send this link to the rater: ' + form.getPublishedUrl());
  Logger.log('Edit the form:               ' + form.getEditUrl());
  Logger.log('Responses spreadsheet:       ' + sheet.getUrl());
}
