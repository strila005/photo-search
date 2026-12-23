# Local photo search

[Українською](README.uk.md)

A Mac program that scans the photo folders you choose, describes every photo with keywords and recognizes the text in it. You can then find photos by typing words, for example “dog snow”, on a simple page in your browser.

The AI models run on your own computer, so your photos are not uploaded anywhere. Descriptions and the interface are available in English or Ukrainian.

## Features

- Describes each photo in one or two sentences with 8–15 keywords.
- Searches by words (including other word forms), by text in the photo and by meaning.
- Filters by the date the photo was taken, if the file has one.
- Works with several folders, including folders on external disks. Search keeps working when the disk is disconnected.
- Never changes, moves or deletes the original photos.
- The scan can be stopped and continued; new photos are added without redoing the old ones.

## Requirements

- A Mac with an Apple chip (M1 or newer), at least 8 GB of memory, macOS 14 or newer
- 18 GB of free disk space for the installation (about 7 GB stays in use)
- [Python](https://www.python.org/downloads/macos/) 3.11, 3.12 or 3.13
- Apple's command line tools (the installer offers them if they are missing)

The program has only been tested on one computer: an M1 with 8 GB of memory, macOS 26 and Python 3.11. It does not work on Windows, Linux or Intel Macs.

## Installation

1. Press **Code → Download ZIP** on this page and unpack the file. Move the folder to where you want to keep it, because it should not be moved after installation.
2. Open **Terminal**, type `sh` and a space, drag the file `install.sh` into the window and press Enter.
3. Choose a language and wait. About 6 GB is downloaded: Python packages, the Ollama model server and two models.

When it finishes, files you can double-click appear in the folder.

## Use

| File | What it does |
|---|---|
| Add folder | Choose a folder, see the number of photos and the estimated time, confirm |
| Open search | Opens the search page |
| Start scan | Continues the scan or processes new photos in the folders already added |
| Stop scan | Stops the scan and keeps everything finished |
| Remove folder | Removes a folder from the search, the photos stay where they are |

Describing one photo takes roughly 15–35 seconds on an M1 with 8 GB, so 1,000 photos take several hours. The scan works while the Mac is plugged in and awake. You can already search during the scan.

Two or three specific words work best. If macOS asks whether Terminal may access a folder, allow it.

JPG, HEIC, PNG and WebP are supported. RAW, TIFF, GIF and videos are skipped, as are photos that exist only in iCloud. Photos from the Photos app have to be exported to an ordinary folder first.

## Language

Run the installer again with the language you want:

```bash
sh install.sh uk
```

New photos are then described in that language, and existing descriptions stay as they were. To write them again, stop the scan, run this in the program folder and start the scan:

```bash
data/venv/bin/python app/redescribe.py
```

To add another language, add its texts to `app/i18n.py` and its word forms to `app/words.py`.

## Privacy

- The search page and the model server are available only on your own computer (`127.0.0.1`).
- The internet is used only by the installer.
- Thumbnails, descriptions and recognized text are stored unencrypted in the `data` folder. **Do not publish or share that folder.** Git ignores it.

## Settings

Optional settings go in `data/config.json`:

| Name | Default | Meaning |
|---|---|---|
| `language` | `en` | `en` or `uk` |
| `ocr_languages` | `["en-US"]`, for `uk` also Ukrainian and Russian | Languages of text in photos, most likely first |
| `model` | `gemma3:4b` | Local Ollama model that can see images; run `install.sh` after changing it |
| `min_free_gb` | `10` | The scan pauses when less disk space is free |
| `port`, `ollama_port` | `8766`, `11436` | Local ports |

## How it works

1. `index.py` reads the date, recognizes text with Apple Vision, makes a thumbnail and computes a SigLIP 2 vector for search by meaning.
2. `scan.py` asks Gemma 3 through a local Ollama server for a description and keywords.
3. `server.py` combines word search and search by meaning and shows the page.

Everything is kept in a SQLite database in `data`. Run the tests with `data/venv/bin/python -m unittest discover tests`.

## Limitations

- Descriptions are written by a small model and are sometimes wrong.
- There is no search for particular people by face.
- NTFS disks have not been tested.

## Uninstalling

Stop the scan, close the search page and delete the program folder. Everything the program installs is inside it.

## Licence

The code is under the [MIT License](LICENSE). The components the installer downloads have their own terms:

- [Gemma 3](https://ai.google.dev/gemma/terms): Gemma Terms of Use, including a [prohibited use policy](https://ai.google.dev/gemma/prohibited_use_policy)
- [SigLIP 2](https://huggingface.co/google/siglip2-base-patch16-224): Apache 2.0
- [Ollama](https://github.com/ollama/ollama): MIT
- [Ukrainian dictionary for pymorphy3](https://pypi.org/project/pymorphy3-dicts-uk/): Creative Commons Attribution-ShareAlike
