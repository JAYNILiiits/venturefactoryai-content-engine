# Model licences

| model | licence | how it was checked |
|---|---|---|
| qwen3:4b | Apache-2.0 | Ollama model page and Hugging Face card |
| qwen3:1.7b, 8b, 14b, 32b | Apache-2.0 (Qwen3 family) | family assumed, pages not individually checked |
| qwen2.5:1.5b | Apache-2.0 | Ollama library page |

Left out on purpose: qwen2.5:3b and 72b, which Ollama lists under the "Qwen license" (not Apache-2.0).
`--model` accepts any tag but does not check its licence. Check it before commercial use.
The engine code has no licence yet; the company decides that.
