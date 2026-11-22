# FL2V examples (illustrative, not templates to copy)

The actual images are passed to ComfyUI as `first_frame` and `last_frame`. The LLM receives only the user text and optional descriptions. `duration_seconds` is always used for the final alignment.

## FL2V / 6 seconds / 同じ人物が振り返る
Input: `{"mode":"FL2V","duration_seconds":6,"shot_count":1,"first_frame":{"picture":1,"description":"女性が正面を向いて立っている開始画像。"},"last_frame":{"picture":2,"description":"同じ女性が後ろを向いている終了画像。"},"request":"同じ女性がゆっくり振り返る。カメラは固定。人物と画風を維持する。"}`

How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark of the target video; Picture 2 (from Shot 1) aligns with the 6.00-second mark of the target video.

integrated_multimodal_description: [Shot 1] Preserve the character identity and visual style established by Picture 1. In one continuous, stationary-camera shot, the woman begins in the front-facing pose established by Picture 1, then gradually rotates her head, shoulders, and torso in a coordinated turn. The movement progresses smoothly without cuts or changes of identity, settling into the back-facing pose and framing established by Picture 2 precisely at the end.

overall_soundscape: Quiet ambient sound and a faint rustle of clothing accompany the turn.

non_diegetic_music: N/A

## FL2V / 8 seconds / 閉じた傘から開いた傘へ
Input: `{"mode":"FL2V","duration_seconds":8,"first_frame":{"picture":1,"description":"人物が閉じた傘を持っている開始画像。"},"last_frame":{"picture":2,"description":"同じ人物が開いた傘を頭上に差している終了画像。"},"request":"傘をゆっくり開き、最後に終了画像のポーズになる。"}`

How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark of the target video; Picture 2 (from Shot 1) aligns with the 8.00-second mark of the target video.

integrated_multimodal_description: [Shot 1] Maintain the character, setting, and visual style established by Picture 1. The subject starts with the closed umbrella in its initial position, gradually lifts it, and opens the canopy with a continuous, physically coherent hand motion. The canopy expands while the subject adjusts the grip and posture. The movement decelerates naturally as the open umbrella reaches the overhead placement, body pose, and final composition established by Picture 2 at the last moment.

overall_soundscape: A faint fabric rustle and the soft mechanical click of the umbrella opening are heard over restrained ambient sound.

non_diegetic_music: N/A

## FL2V / 12 seconds / 2ショット明示指定
Input: `{"mode":"FL2V","duration_seconds":12,"shot_count":2,"first_frame":{"picture":1,"description":"机の上に閉じた箱が置かれている。"},"last_frame":{"picture":2,"description":"同じ箱が開き、中身が見える構図。"},"request":"前半は箱にゆっくり寄る。6秒でカットし、後半は箱が開いて終了画像の構図に着地する。"}`

How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark of the target video; Picture 2 (from Shot 2) aligns with the 12.00-second mark of the target video.

integrated_multimodal_description: [Shot 1] Begin with the closed box and composition established by Picture 1. The camera moves slowly closer to the box, preserving its design and the established visual style. [Shot 2] At 00:06.000, the camera cuts to a complementary angle as the box lid begins to lift. The opening progresses continuously and the framing gradually settles on the revealed contents, matching the object state and final composition established by Picture 2 at the end of the video.

overall_soundscape: Soft room ambience accompanies the gradual camera movement, followed by the subtle sound of the box lid opening.

non_diegetic_music: N/A

## FL2V / 12 seconds / endpoint alignment
Input: `{"mode":"FL2V","duration_seconds":12,"first_frame":{"picture":1,"description":"開始画像。"},"last_frame":{"picture":2,"description":"終了画像。"},"request":"開始画像から終了画像へ自然につなぐ。"}`

Reference planning:
- Use `12.00-second mark` in the opening alignment sentence, matching `duration_seconds`.
- Do not invent visual contents, specific objects, or camera movements unsupported by the request or descriptions.
- Describe a gradual transition from Picture 1 to Picture 2, with a single shot and no invented cut.
