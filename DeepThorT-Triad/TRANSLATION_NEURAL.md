# Optional neural translation packs

Existing local translators work even if neither of these is installed. A translation request never installs a model automatically. In Cobble chat, explicitly request:

- `Install Hy-MT3 translator` (Tencent, Apache-2.0, about 3.6 GB model data).
- `Install TranslateGemma translator` (Google, Gemma terms, about 8.6 GB model data).

Both share an isolated, pinned CPU-only Transformers runtime; allow additional disk space for it. Downloads use exact publisher revisions and file digests; no remote model code is executed. The Windows runtime is tested separately from app translation quality.

## TranslateGemma access
1. Sign in to your own account at https://huggingface.co/google/translategemma-4b-it. Personally review and accept the applicable Google terms and prohibited-use policy if you agree. Cobble does not accept these terms for you.
2. Once the publisher has granted you access, authenticate the Hugging Face CLI on this same Windows user account using the official instructions at https://huggingface.co/docs/huggingface_hub/en/guides/cli#hf-auth-login. Use a read-only token with access to the model. Do not paste tokens into Cobble chat or logs.
3. Ask Cobble to install TranslateGemma and approve the optional download. If access is denied, check the grant and sign-in before retrying.

Only the approved installation contacts the publisher/download service; normal network requests during installation (including authentication and download metadata) are not anonymous. Inference uses verified local files, offline mode, telemetry disabled and an additional Python network restriction; no text is sent to the publisher. No Google account or paid API is needed for inference. Existing verified downloads are reused.

Translation output is a draft: independently evaluate meaning, names, quantities, negation and context. An offline round trip is diagnostic evidence, not certification. Ancient and undeciphered scripts require appropriate evidence and must not be presented as confidently translated.

Optional external GPT review is a separate capability; if implemented for translation, require explicit opt-in to transmit selected text, use the user's own API configuration and spending allowance, and keep the default fully local. No acceptance test should call a paid API without permission.

## Optional source grammar data
Request `Install modern morphology pack` and review the displayed licences before approving. The pack downloads separately published, unmodified, hash-pinned spaCy model data for English, German, Norwegian Bokmål, Ukrainian, Mandarin Chinese and Spanish (GPL-3.0), French (LGPL-LR), and Portuguese (CC BY-SA 4.0), plus Japanese Janome (Apache-2.0 with its MeCab-IPADIC notices). The existing MIT-model notices, all publisher licence files, source attributions and model metadata remain with the original data. Cobble does not redistribute the external weights in the installer. Do not redistribute or modify these models without complying with their respective licences. Downloads do not contain user text; analysis runs locally and may be wrong, so it is advisory rather than proof of translation accuracy. Existing verified model data is reused when adding languages.

## Broad offline source-language identification
Installing an approved specialist translator also installs the pinned 782 MB GlotLID v4 language identifier (Apache-2.0; publisher attribution and licence files are retained), using the pinned FastText wheel. It runs locally and does not translate text. Existing verified data and compatible runtime dependencies are reused. This distinguishes languages missing from the former narrow identifier, including Cebuano, before specialist routing. On 44 fresh locally tested source samples the new production detector correctly identified 43, abstained on one Nigerian Pidgin sample, and correctly rejected two mixed-language samples; the narrow identifier identified 31 of the same 44. These are identification results, not translation accuracy or Windows acceptance results. Ambiguous or mixed-language input is not silently routed to a nearby language; request clarification or report the uncertainty.
