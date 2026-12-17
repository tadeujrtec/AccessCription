# AccessCription

AccessCription is an NVDA add-on that uses AI to describe screens and images,
dictate by voice, rewrite text and answer questions about content. It is built
for blind and low-vision users first: every action returns an accessible result
and can be spoken while the answer arrives.

Version 1.0.0 is the first stable release. It stays **local first**:
AccessCription downloads the models once and, after that, Describe, Dictate,
Translate, Rewrite and Ask work without internet, using llama.cpp and
whisper.cpp managed by the add-on. There is no telemetry and no WebView.

Optional online models, off by default. Turning on
**Allow online models** in settings (Online models group) lets each function
run on this computer or online: dictation, dictation cleanup and rewrite through Groq (same key),
translation through Microsoft Translator (no key), and description and
questions through Gemini. Online translation, dictation, cleanup,
rewrite, description and questions already work end to end, with the
encrypted key fields and the test-key button in settings. The Gemini
model and the Groq model for cleanup and rewrite are fixed, chosen by
AccessCription.
Dictation cleanup only corrects; style lives in rewrite, which opens a
mode dialog (correct, formal, casual, summarised, detailed, technical,
relaxed or a free instruction). Only the chosen function's content
leaves the computer, and only when you run the command; with no internet or
an online error, AccessCription falls back to the local model on its own and
says so. If the provider is overloaded or the connection drops, the online call is repeated first: the **Online attempts on temporary error** field (Online models group, 0 to 5, default 2) chooses how many times, waiting 5 seconds between attempts.

## Requirements

- NVDA 2026.1 or newer (Windows 10/11, 64-bit).
- **Local runtime:** about 3.4 GB for the recommended set (vision, speech and
  both servers) or about 2.4 GB for the text-only set. One internet connection
  is needed to download the components; after that, no internet is used.
- No extra Python packages are needed inside NVDA.

## Install

1. Download `AccessCription-1.6.3.nvda-addon` from the releases page.
2. Press Enter on the file, or use NVDA menu → Tools → Add-on Store →
   Install from file.
3. Restart NVDA when asked.

## First steps

1. Open NVDA menu → Tools → AccessCription → **Local models and runtime…**,
   or Settings → AccessCription → **Download and manage models…**. The
   interface follows the NVDA language and is available in Portuguese
   (Brazil and Portugal), English, Spanish, French, German and Italian.
2. Press **Download recommended** and wait. Downloads can be cancelled and
   resumed; every file is checked with SHA-256.
3. Close the dialog. The runtime starts automatically on the first action and
   can be started or stopped manually in the same dialog.
4. Press **NVDA+Alt+Space** to open the command palette.

Dictating silence says "No audio detected." and inserts nothing. Describing the screen, a window or the focus works with NVDA's screen curtain on: it is lifted only for the capture and restored immediately afterwards, exactly as it was.

The recommended set includes the Qwen2.5-VL 3B vision model, its projector,
Whisper Base and the llama.cpp/whisper.cpp servers. A text-only set (Qwen2.5 3B
Instruct and Whisper Base) is available for computers with less disk space.

On each update, a what's-new window shows what changed, with the friendly
history of recent versions (0.4.3 onwards), newest first. Re-read it any
time from the palette, the Tools menu or the **Read the what's new** button
in settings (System group), where **Show what's new on update** also turns
it off; the window itself has a "Don't show what's new on future updates"
checkbox. It opens modeless, a couple of seconds after NVDA starts, once
per version.

## Features

### Describe

The palette offers a smart action plus explicit scopes:

- focused control;
- current window;
- whole monitor;
- clipboard image or text;
- NVDA navigator object.

AccessCription captures a PNG of the screen area, adds bounded accessibility
context, focus and selection information, and asks the model to describe the
result. The answer is spoken sentence by sentence and shown in a non-modal
panel with **Copy**, **Insert**, **Repeat**, **Change model**, **Stop** and
**Copy diagnostic** buttons. `Esc` closes the panel.

### Translate

Local translation with the same model as description, no internet, or online
through Microsoft Translator, with no key, if you turn online models on and
choose online translation in settings. With no internet or an online error,
it falls back to the local model on its own and says so.
**Dictate and translate** transcribes speech (source language automatic)
and delivers the text already translated and punctuated in the target
language from settings, following the dictation mode. **Translate
selection** and **Translate clipboard** use the source (with Automatic)
and target languages from settings; the result is spoken and shown in the
panel, with Copy and Insert. The commands live in the palette and the
Tools menu and can get shortcuts in Input Gestures.

**Translate the last spoken text** translates the last thing NVDA
said, between the same source and target languages. Only the last
useful text is kept, in memory only and never on disk;
AccessCription's own speech and palette navigation never enter this
capture.

### Dictate

The same command starts and stops recording (Windows MCI, default input
device). After transcription, the text can be:

- reviewed before inserting (default);
- inserted directly into the previously focused control;
- copied to the clipboard.

Optional spoken punctuation commands ("comma", "period", "new line", etc.) are
applied locally. Optional LLM cleanup can fix punctuation only, or do a light
full cleanup without changing meaning; with cleanup off, dictation does not load
the text model. Dictation uses the local Whisper model.

### Rewrite

Rewrite uses the current selection; if there is no selection, it uses the
clipboard. Presets include Improve, Summarize, Formal, Informal, Bullets,
Reply and Translate. By default the rewritten text is shown for review before
replacing the original selection or copying it.

### Ask

Ask opens a conversation dialog. You can attach the current selection, clipboard
text, screen/accessibility context and/or a screen image, then ask follow-up
questions. Answers can be spoken while they arrive.

**Ask about the last image** asks follow-up questions about the last described image (for example, the colour of a piece of clothing) without describing it again. The question can be typed or dictated; the image and its description stay only in memory, stopping the models does not erase them, and closing NVDA does. The window stays open after each answer, with the questions and answers kept in it to re-read; Enter asks the next one, Esc or Close closes it. Pressing Enter opens no extra window: NVDA just says “Asking…” and the answer goes into the history in the same window. The history is a list: the initial description is its first item, and each question and each answer is one item holding the full text, readable with the arrow keys, and Copy conversation copies it all, description included. The dictation vocabulary starts with a short list of proper names; edit it in settings, Dictation group, comma-separated.

### History

When history is enabled, rewrites, dictations (optional) and Ask conversations
are saved locally and encrypted with Windows DPAPI (bound to the Windows user
account). The History dialog can copy, insert, rename, pin, export or delete
items. It can be turned off in settings.

## Local runtime

- **Components:** llama.cpp `b13171` (CPU, x64) for text and vision, and
  whisper.cpp `b5907` (CPU, x64) for speech, both pinned and verified.
- **Models:** Qwen2.5-VL 3B Instruct Q4_K_M with an f16 vision projector,
  Qwen2.5 3B Instruct Q4_K_M (text only), Whisper Tiny/Base/Small.
- **Storage:** the binaries are extracted to `runtime/` and the models to
  `models/` in the add-on data folder. Downloads go to `downloads/`.
- **Lifecycle:** servers start lazily on `127.0.0.1` with a free port, use one
  model at a time per server and shut down after 10 idle minutes
  (embedded default).
- **Settings:** one single AccessCription category, in groups: dictation and
  description models, editable description prompt (detail level is asked for
  there), dictation language, mode and cleanup, vocabulary, speaking results
  and log level. Technical tuning
  (automatic CPU threads, context, idle timeout, request timeouts) is embedded
  in code.
- **Offline by default:** after the download, nothing uses the network
  unless you turn online models on and pick an online function. The local
  client only talks to `127.0.0.1`/`localhost`.

## Shortcuts

Only one gesture is bound by the add-on: **NVDA+Alt+Space** opens the palette.
All other commands are available in NVDA menu → Preferences → Input Gestures →
**AccessCription**, so you can assign a gesture that does not conflict with
your setup. The add-on never binds extra gestures automatically.

Available commands include Describe (focus/window/screen/clipboard/navigator),
Dictate, Rewrite, Ask, History, Open settings and Stop the models and free
memory (stops the local models and frees memory, cancelling any running
task or recording; they restart on their own on next use).

While a task works, a short beep every 2 seconds shows it has not frozen
(first beep only after 2 seconds, so quick tasks never beep; dictation
recording never beeps). It can be turned off in Settings, Results group,
"Beep while working".

## Privacy

- With online models off, nothing leaves this computer: text, images and
  audio are processed by the local servers. With them on, only the content
  of the function chosen as online is sent to its provider, and only when
  you run the command.
- Gemini and Groq keys live in `secrets.dat`, encrypted with DPAPI and bound
  to your Windows account; never in plain text, never in the log.
- Model downloads contact GitHub and Hugging Face only when you press a
  download button; the add-on never checks for updates silently.
- Prompts, answers, images and audio are never written to the log. Diagnostics
  are redacted before they reach the clipboard or the file.
- Local history is encrypted with DPAPI (bound to your Windows account) and can be disabled or cleared.
- There is no telemetry, analytics, crash reporting or remote logging.

## Data folder

Everything lives in `%APPDATA%\nvda\accesscription` (or the equivalent folder
for a portable NVDA copy):

```
accesscription/
  prompts/           your prompt overrides
  history/           encrypted local history
  logs/              redacted log, rotating
  models/            downloaded local models
  runtime/           extracted llama.cpp and whisper.cpp servers
  downloads/         partial and verified downloads
  secrets.dat        encrypted online keys (DPAPI)
```

If you come from an earlier version, `providers.json` is no longer used and
can be deleted. `secrets.dat` holds the encrypted online keys from 1.0.0 on.

Uninstalling asks whether to delete this folder. Declining keeps your settings
and models for a future reinstall. Updating the add-on never deletes it.

## Current limitations

- Model processing is chosen in settings: Automatic (CPU, fastest in
  tests on integrated graphics), CPU only, or Graphics card. Graphics
  card uses the Vulkan runtime (an optional download in the model
  manager, meant for dedicated cards) and falls back to CPU automatically
  if the card does not respond. whisper.cpp stays CPU-only. Without a
  dedicated GPU, describing an image can take tens of seconds; photos and
  clipboard images are reduced to 1024px for speed, screen/window captures
  keep 1568px.
- Model downloads need internet once; there is no background update check.
- Online models are optional and off by default. Online translation
  (Microsoft Translator), dictation, cleanup and rewrite (Groq) and
  description and questions (Gemini) work, falling back to the local
  model automatically with a warning on error, quota or no internet. Groq recordings above about 25 MB (roughly 13 minutes) go
  straight to the local model.
  There is no support for external servers such as Ollama or LM Studio.
- Only x64 is packaged. ARM64 builds are not included in this release.
- Interface, help and prompt files ship in Portuguese (Brazil and Portugal),
  English, Spanish, French, German and Italian, following the NVDA language.
- The official SCons build path is supported by the template, but this machine
  may not have SCons/gettext/markdown installed; `tools/build_addon.py` creates
  the installable bundle with the standard library.

## Development

The add-on follows the official NV Access Add-on Template and stores strings
for translation with gettext.

```text
addon/
  globalPlugins/accesscription/
    core/        configuration, errors, jobs, router, history, encryption, text
    providers/   llama-server HTTP client and whisper.cpp client (localhost only)
    runtime/     catalog, verified downloads and process management
    tasks/       prompts, describe, dictate, rewrite, ask, context
    audio/       MCI recorder and WAV helpers
    imaging/     screen and clipboard capture
    ui/          palette, result panel, dialogs, speech, settings
    prompts/     built-in prompt files (pt, en, es, fr, de, it)
  locale/        translated manifests and interface strings (pt, en, es, fr, de, it)
  doc/           user documentation
tests/           unit tests that run outside NVDA
tools/           packaging helpers
```

Run the tests with:

```powershell
py -3.13 -m unittest discover -s tests -t .
```

Build with SCons (official path):

```powershell
scons
```

Or, without SCons installed, create the installable bundle with the helper:

```powershell
py -3.13 tools/build_addon.py
```

The bundle is written to `dist/`.

## License

AccessCription is free software under the GNU General Public License, version 2.
See `COPYING.txt`.
