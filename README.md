<p align="center">
  <img src="docs/images/banner.png" alt="VaidyaBot: ask the Sanskrit medical classics" width="100%">
</p>

**VaidyaBot** (*vaidya* = physician) is a research assistant for the classical works of Ayurvedic medicine, made for research on gynaecology, obstetrics and fertility in ancient India. You ask a question in plain English. VaidyaBot looks up the relevant passages in the Sanskrit texts and writes an answer that is meant to rest only on those passages, with a verse reference for each statement, so that you can check it yourself.

<p align="center">
  <img src="docs/images/start.png" alt="The start screen of VaidyaBot" width="80%">
</p>

## What it does

| | |
|---|---|
| 📜 **Answers with sources** | Next to each source you see the Sanskrit, a proposed English translation and the commentaries on that verse. |
| 🔤 **Word by word** | A grammatical analysis of each verse helps to check the translation. |
| ⚖️ **Comparing** | Ask what Caraka, Suśruta and Vāgbhaṭa each say, or put two digital editions of a text side by side. |
| 💬 **Follow-up questions** | *"And what does Suśruta say about it?"* |
| ✏️ **The researcher decides** | Correct a translation, add a passage that was missed, or leave a note. VaidyaBot takes it into account with questions it fits. |
| 📚 **Your own articles** | Add research articles as PDF. What scholars say is shown apart from what the Sanskrit texts say. |
| 🔎 **Further reading** | Suggestions from a scholarly bibliography of about 6,500 titles. |
| 📄 **Export** | Save an answer with its sources as a Word report or an Excel file. |

## How it works

1. **Search.** VaidyaBot searches the Sanskrit texts and their translations, on words and on meaning.
2. **Select.** The passages that fit your question best are chosen, together with the verses around them.
3. **Write.** A language model writes the answer from these passages and names the verse for each statement.
4. **Check.** You read the sources next to the answer and correct where needed. VaidyaBot remembers your corrections.

## The models

**While you use VaidyaBot**

| Task | Model | Runs |
|---|---|---|
| Writing the answer, and the summary of your own articles | [Claude Sonnet 4.5](https://openrouter.ai/anthropic/claude-sonnet-4.5) (standard) or [GPT Astra](https://openrouter.ai/openai/gpt-6-astra) | online |
| Small steps around the answer: understanding a follow-up question, suggesting Sanskrit search terms, choosing the notes and reading suggestions that fit | [Claude Haiku 5.5](https://openrouter.ai/anthropic/claude-haiku-5.5) | online |
| Searching the texts by meaning | [text-embedding-3-large](https://openrouter.ai/openai/text-embedding-3-large) | online |
| Putting the passages found in order | [mmarco-mMiniLMv2-L12-H384-v1](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1) | on your computer |
| Searching your own articles, and searching the texts offline | [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) | on your computer |

The online models are used through [OpenRouter](https://openrouter.ai), with your own key. VaidyaBot can also write its answers with an open-source model on your own computer. That works offline, but is slower and makes more mistakes. The installation package does not include such a model.

**Used beforehand, to prepare the texts**

| Task | Model |
|---|---|
| English translation of the Sanskrit | [MITRA](https://huggingface.co/buddhist-nlp/mitra-qwen35-translate) (`mitra-qwen35-translate`) by Dharmamitra, run on a computer of the Ghent Centre for Digital Humanities |
| Word by word analysis | [ByT5-Sanskrit](https://huggingface.co/chronbmm/sanskrit5-multitask) (`sanskrit5-multitask`), run on the same computer |
| Dividing translations that ran two verses together | [Claude Haiku 5.5](https://openrouter.ai/anthropic/claude-haiku-5.5) |

## The texts

| Work | Commentaries |
|---|---|
| Carakasaṃhitā | Cakrapāṇidatta |
| Suśrutasaṃhitā | Ḍalhaṇa; Gayadāsa (in part) |
| Aṣṭāṅgahṛdaya | Aruṇadatta; Hemādri (in part) |
| Mādhavanidāna | Vijayarakṣita and Śrīkaṇṭhadatta; Vācaspati |
| Śārṅgadharasaṃhitā | Āḍhamalla; Kāśīrāma |

## Please keep in mind

- The translations are **machine translations** and contain mistakes. They are proposals, not a scholarly edition.
- An answer rests on a selection of passages. Always read the sources before you use it.
- VaidyaBot is made for historical and philological research. It does **not give medical advice**.

## What is in this repository

This repository holds the program only. The texts, the search index, the search models and the user guide are part of the installation package for Windows and are not included here, so the program does not run from this repository alone.

<details>
<summary>For developers</summary>

- `app/`: the chat interface ([Chainlit](https://chainlit.io))
- `rag/`: search, answers, follow-up questions, notes, articles, corrections, updates
- `public/`: the panels and the look of the app
- `scripts/build_release.py`: builds the installation package for Windows
- `scripts/export_repo.py`: copies the program from the working folder to this repository

**Publishing an update.** In the working folder:

    python scripts/export_repo.py --release "What is new, in English"

Then commit and push in this repository. An installed VaidyaBot compares `vaidyabot_version.json` with its own version when it starts and offers the update. Texts, index, key, conversations, notes, articles and corrections are never touched. `Start_VaidyaBot.bat`, new data files and new Python packages are not updated this way: they need a new installation package.

</details>

## With thanks to

- the [Suśruta Project](https://sushrutaproject.org) for the electronic texts, and [SARIT](https://sarit.indology.info) for the second edition used in the comparison
- [Dharmamitra](https://dharmamitra.org), whose open models made the English translations and the word analysis
- Dominik Wujastyk for the [bibliographies](https://github.com/wujastyk/bibliographies) behind the reading suggestions
