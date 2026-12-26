<div style="display:flex; align-items:center; justify-content:center; gap:28px; flex-wrap:wrap">
<img src="/public/logo_light.png" alt="VaidyaBot emblem"/>
<img src="/public/vaidyabot_text.png" alt="VaidyaBot"/>
</div>

**VaidyaBot** (*vaidya* = physician) is a chat application for philological research on the great classics of Ayurvedic medicine, above all the *Bṛhattrayī*, with special attention to gynaecology, obstetrics and fertility.

## The texts

| Work | Author | Edition | Commentators |
|---|---|---|---|
| **Carakasaṃhitā** | Caraka | Trivikrama Ācārya 1941 | Cakrapāṇidatta |
| **Suśrutasaṃhitā** | Suśruta | Trivikrama Ācārya 1938 | Ḍalhaṇa; Gayadāsa (Nidānasthāna only) |
| **Aṣṭāṅgahṛdaya** | Vāgbhaṭa | Kunte et al. 1939 | Aruṇadatta; Hemādri (in part) |
| *Mādhavanidāna* | Mādhavakara | Trivikrama Ācārya 1955 | Vijayarakṣita / Śrīkaṇṭhadatta; Vācaspati |
| *Śārṅgadharasaṃhitā* | Śārṅgadhara | Śāstrī 1931 | Āḍhamalla; Kāśīrāma |

All texts come from the **eTexts of the Suśruta Project**: about 29,900 passages of root text and 21,700 of commentary. Standard searches cover the first three works; you can add the other two in the settings.

## Choosing commentators

- By default VaidyaBot searches the **root texts only**. In the settings (the gear icon in the message box) you choose **which commentators to search as well**, one or more.
- Whatever you choose, the source panel of every verse has a button for **each commentary on that verse**. Click to open or close it.

## Your OpenRouter key

The online models work with your own account on [openrouter.ai](https://openrouter.ai). The button **🔑 OpenRouter key** below the welcome message shows the steps and lets you fill in or replace your key. A question costs about 1.5 to 3.5 cents. The key stays on this computer. Do not type it as an ordinary message.

## How it works

Your question is searched in three ways at once: **literally** (keywords, also inside Sanskrit compounds), **by meaning** (across the Sanskrit and the translations), and via the **gynaecological glossary** (about 190 technical terms that link your English description to the Sanskrit terminology). The best passages are given to the language model, which is instructed to answer **only from those passages**, with a source reference for every statement. If the answer is not in the passages, it should say so.

## Asking follow-up questions

You can simply continue: *"And what does Suśruta say about it?"*, *"Can you quote the Sanskrit of passage 6?"* or *"Shorter, please"*. VaidyaBot turns this into a complete question, shows you how it understood it, and searches the texts again. The earlier conversation only serves to understand your question; it is never used as a source.

- For a completely new subject, a **new chat** (top left) works best.
- Not understood correctly? Ask the question again in full.
- You can also reopen an earlier conversation from the sidebar and continue there.

## Which language model?

You choose this under **Language model** in the settings (the gear icon in the message box).

| | Online, via OpenRouter (standard) | Open source, on this computer |
|---|---|---|
| Internet | needed | not needed |
| Cost | a few cents per question | none |
| Speed | usually within half a minute | can take a few minutes |
| Accuracy | best | makes more mistakes, reads fewer passages |
| Your question | is sent to the online service | stays on this computer |

The open-source model is listed only if it is installed. Whichever you choose, always check important statements against the passages.

## What you see with each source

- **Location**: work, sthāna, chapter.passage (e.g. *Suśrutasaṃhitā, Śārīrasthāna 3.11*), following the numbering of the eTexts
- **Type**: verse (śloka), prose, or commentary with the name of the commentator
- **Original Sanskrit** in IAST transliteration, with variants where the edition gives them
- **Proposed working translation**, made by a machine as a reading aid. Always check important passages against the Sanskrit
- **✓** on the source button: the answer refers to this passage
- **neighbouring verse**: the verse just before or after a found passage. The online models read these too; you only see the ones the answer uses
- **Back to the source**:
  - 📖 *edition PDF p. N* opens the digital edition (SARIT 2018) at the page of this verse, if it was matched there
  - 🌐 *read online (eSuśruta)* opens the full chapter on the website of the Sushruta Project, with Ḍalhaṇa's commentary next to the root text
- **🔍 Compare versions** shows the eTexts and SARIT versions of the verse side by side

## Correcting mistakes

1. Click a source button below an answer; the panel opens on the right.
2. Click **✏️ edit** next to *Sanskrit* or *Proposed translation*.
3. Change the text and click **Save**. Your version is shown from now on, marked *"corrected by you"*.
4. Is the **location** wrong (chapter or verse number)? Click **🚩 reference is wrong** and describe the problem; the administrator will fix it.

**How is this kept?**

- The **transmitted text is never overwritten**. Your corrections are a separate layer on top of it, like a critical apparatus.
- Every correction is recorded **with its date** in one register on your own computer (folder *VaidyaBot data*), so it can always be undone. That folder is separate from the program, so an update never touches your work, and a backup copy is made every day you use VaidyaBot.
- Machine translations stay marked as *proposed*; your corrections are recognisable as *yours*.
- Searching itself still uses the original text; your corrected version is what you and the language model see.

## Tips

- Ask in English or with Sanskrit terms. Diacritics are not needed: *garbhasaya* also finds *garbhāśaya*. Dutch questions work too, but the answer is in English.
- Click **⬇ Export to Excel** below an answer to save its sources (typing **export** also works), or **📄 Download as report** for a Word file.
- In the settings you can limit the search to one work.
