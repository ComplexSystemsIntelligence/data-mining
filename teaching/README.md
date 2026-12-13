# Teaching materials – Data Science

This folder contains the **lecture slides** and **self-check quizzes** belonging to the chapters of the textbook, together with the sources needed to produce them. The materials are generated from the text, figures and formulas of the textbook, so a single rerun keeps them in step with changes to the book.

**On the website:** [https://complexsystemsintelligence.github.io/data-mining/teaching/](https://complexsystemsintelligence.github.io/data-mining/teaching/)

## Contents

| Item | Location | Description |
|:--|:--|:--|
| Overview page | `teaching/index.html` | the slides (PPTX, PDF) and the quiz of every chapter |
| Self-check quizzes | `teaching/quizzes/NN.html` | one self-contained HTML file per chapter; runs in the browser without installation |
| Question banks | `teaching/questions/NN.txt` | 270 questions, 15–25 per chapter; hand-editable text format |
| Slides | `teaching-materials` branch | 15 editable PowerPoint decks and their PDF versions |
| Slide template | `teaching/template/` | the official slanted-line PowerPoint template of the University of Pannonia |
| Settings | `teaching/book.json` | the book's title and web addresses and the recognition of the closing sections of the chapters |
| Generator | `teaching/generator/` | the Python program that produces the slides and the quizzes |

The binary slide files are kept not on the `main` branch but on the separate `teaching-materials` branch, so the source repository stays small. When the website is built, the workflow copies the quizzes from the `main` branch and the slides from the `teaching-materials` branch into the `teaching/` folder of the site.

## Structure of the slides

Every chapter has a deck intended for a 90-minute lecture, following the order of the sections of the textbook:

1. **Opening:** the questions of the chapter, the learning outcomes and the lecture outline (an overview of the sections).
2. **Section by section:** a section opener with the focus and key concepts of the section, followed by the concepts, figures, tables and formulas of the textbook; the formulas appear as editable Office Math (OMML) objects.
3. **Check yourself:** 2–3 short questions from the question bank at the end of each section; the answer and the explanation are in the speaker notes.
4. **Closing:** the summary of the chapter, the review questions of the textbook, the related practical exercise, the sources and the topic of the next lecture.

Every slide has detailed **speaker notes** (explanation, the web address of the textbook section, the solutions of the questions). Where the textbook offers an interactive browser app, a “Try it!” slide points to it with a QR code and a link.

## The self-check quizzes

On every start a quiz draws 12 questions from the question bank of the chapter, in proportion to the sections. Question types: single correct answer, multiple correct answers, true/false statement, numerical problem (with tolerance) and matching. After every answer immediate feedback and an explanation appear, with a link to the corresponding section of the textbook. The result is stored only in the student's browser; the quiz sends no data anywhere.

## Regenerating the materials

From the repository root:

```bash
python teaching/generator/build.py quiz           # quizzes and overview page from the question banks
python teaching/generator/build.py slides         # the slides of every chapter into teaching/slides/
python teaching/generator/build.py slides 3 7     # only those of the given chapters
python teaching/generator/build.py digest 5       # digest of the sections of a chapter (for writing questions)
```

The quizzes need Python 3.10+ and Pandoc (or Quarto, which bundles Pandoc). The slides also need `python-pptx`, `Pillow`, `lxml`, `PyYAML` and `segno`, plus XeLaTeX and `pdftoppm` for the fallback images of the formulas; the PDF versions are made with LibreOffice (`soffice --headless --convert-to pdf`).

Publishing the slides: upload the finished PPTX and PDF files to the `teaching-materials` branch (to the root of the branch), then refresh the website by running the GitHub Actions workflow “Build and publish the book” manually.

## Format of the question banks

```text
# comment
@ sec-label              the following questions belong to this section of the textbook
E: question              one correct answer ("+" correct, "-" wrong)
+ correct answer
- wrong answer
= explanation (shown after the answer)

T: question              several correct answers (every "+" line is correct)
I+: statement            true statement (I-: false statement)
S: question              numerical question
> 42.4 ± 0.5 HUF         correct value, absolute tolerance and unit ("± 2 %": relative tolerance)
P: question              matching (at least three pairs, with different right-hand sides)
~ left side :: right side
```

Questions are separated by blank lines. Numbers use a decimal point; a thousands separator (`24,172.7`) and, for compatibility, a decimal comma (`0,5`) are also accepted. The generator checks every question (section label, number of correct answers, number format, matching pairs) and stops if a bank contains an error.

## Known limitations

- The formulas are placed on the slides as OMML objects editable in PowerPoint, together with a fallback image for LibreOffice and other viewers. Editability has not yet been tested in Microsoft PowerPoint.
- The slides are generated from the text of the textbook; the lecturer may freely change the emphasis or add examples in PowerPoint. Manual changes are overwritten on regeneration, so save your own version under a different name.
- The slide template is the Hungarian template of the University of Pannonia; its layout names are therefore Hungarian.

## Licence

The slides and the quizzes are licensed like the textbook: [CC BY-NC 4.0](../LICENSE). The generator: [MIT](../LICENSE-CODE).
