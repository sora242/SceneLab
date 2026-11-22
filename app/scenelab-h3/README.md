# SceneLab H3 prompt resources

`app/video_prompt.py` builds the text-only LLM request for the selected generation mode. SceneLab sends the actual media to ComfyUI.

The four SceneLab mode-specific skills are version `0.1.0`. Run `Setup.bat` from the SceneLab folder to download the official resources to `data/h3-prompt-writing/`. See [the manual](../README.txt) for the manual installation paths.

| Mode | Mode directory | Media descriptions in the LLM user message |
| --- | --- | --- |
| I2V | `i2v/` | A nonblank opening-image description is appended to the LLM's `request`. The saved motion instruction stays unchanged. |
| FL2V | `fl2v/` | `first_frame` and `last_frame` identify Picture 1 and Picture 2 and carry their descriptions. |
| R2V | `r2v/` | `references` contains image entries with `picture`, `role`, and `description`, and video entries with `movie` and `description`. |
| AddGuide | `addguide/` | `guides` contains independently numbered `picture` and `movie` entries with `time_seconds` and `description`. Video entries also carry their own `duration_seconds`. |

Every mode sends `mode`, the total `duration_seconds`, and `request`. SceneLab includes `shot_count` only when explicitly set. R2V and AddGuide number pictures and movies independently, starting at 1. In AddGuide, `time_seconds` is the placement in the output timeline and an individual guide's `duration_seconds` is its usable clip length.

The system message uses the selected mode's `system_prompt.txt`. SceneLab expands its placeholders with the official H3 skill and base guide, plus the reference guide for R2V. It also adds the selected mode's `SKILL.md` and `examples.md` and the shared direction files under `common/`. The mode-specific files define the output structure and media-label semantics.
