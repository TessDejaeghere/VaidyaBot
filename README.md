# VaidyaBot

Chat application for philological research on classical Ayurvedic texts in Sanskrit. It answers questions **only** from the texts, with a verse reference for every statement, and shows the Sanskrit, a proposed English translation and the commentaries next to each source.

This repository holds the program only. The texts, the search index, the search models and the API key are part of the installation package and are not included here.

- `app/`: the chat interface (Chainlit)
- `rag/`: search, answers, follow-up questions, corrections, updates
- `scripts/build_release.py`: builds the installation package for Windows
- `scripts/export_repo.py`: copies the program from the working folder to this repository

## Publishing an update

In the working folder:

    python scripts/export_repo.py --release "What is new, in English"

Then commit and push in this repository. An installed VaidyaBot compares `vaidyabot_version.json` with its own version when it starts and offers the update. Texts, index, key, conversations and corrections are never touched.
`Start_VaidyaBot.bat` is not updated this way: a change to that file needs a new installation package.
