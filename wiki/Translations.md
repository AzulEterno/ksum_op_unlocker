# Appearance and translations

**Settings** controls language, interface scale (80–110%), automatic, light, dark
and pure-black modes, Monet, accent colors, palette style and color standard.
OP Unlocker stores these preferences under its own keys in the WebView’s local
storage. The interface and common diagnostics include Simplified and Traditional
Chinese translations. [Appearance attribution](Attribution.md)

## Replaceable translations

[OhMyKeymint](https://github.com/ITxiao6666/OhMyKeymint) loads separate XML catalogs
at runtime. OP Unlocker uses that model with flat **JSON dictionaries**, one file
per language. All shipped languages use JSON, including English and both Chinese
variants. Translations are data files copied into the package; they are fetched
at runtime rather than compiled into JavaScript.

- Source: `src/webui/public/locales/strings/<language>.json`.
- Installed: `/data/adb/modules/op_unlocker/webroot/locales/strings/<language>.json`.
- Language names/index: `locales/languages.json` beside `strings/` in either tree.

For example, `zh-CN.json` contains `"opu_dashboard": "概览"`. Replace that file
with a UTF-8 JSON object of translation-key/string-value pairs, then reopen/reload
the WebUI. Fetches bypass the cache. No Node build is required to replace an
installed bundle. For a new language, copy a bundle to `<language>.json` and add
its code/display name to `languages.json`; it then appears in Settings after reload.
Use language codes such as `fr`, `es-ES`, or `zh-Hant`; filenames cannot contain paths.
Normal module updates replace these installed assets, so retain custom copies
outside the module directory and reapply them after updating.

Keep translation keys and placeholders (`%s`, `%1$s`, `%%`, etc.) intact. JSON
`\n` escapes represent line breaks. Missing keys use English; malformed, non-string
or missing selected bundles fall back to English. Text is rendered as text, not
HTML. Saved language preferences, system-language detection and RTL layouts remain
supported. Original diagnostic logs remain untranslated.
