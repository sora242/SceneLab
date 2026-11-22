# SceneLab AddGuide examples (illustrative; not templates)

## Example 1: two image instants and one video interval
Input:
```json
{
  "mode": "AddGuide",
  "duration_seconds": 12,
  "shot_count": 1,
  "guides": [
    {"picture": 1, "time_seconds": 0, "description": "アニメ調の女性が正面を向いて立っている。"},
    {"movie": 1, "time_seconds": 3, "duration_seconds": 4, "description": "女性が右へ歩きながら振り返る。"},
    {"picture": 2, "time_seconds": 10, "description": "同じ女性がカメラに向かって微笑んで立っている。"}
  ],
  "request": "同じ女性が歩き始め、途中で振り返り、最後はカメラに向かって微笑む。カメラ固定。人物と画風を維持する。"
}
```
Output:
```text
integrated_multimodal_description: [Shot 1] In one continuous, fixed-camera shot, the woman initially stands facing the camera. She begins to walk at an unhurried pace. From around 3 to 7 seconds, she walks toward the right while turning to look back, coordinating her head, shoulders and torso with her steps. After the turn, she gradually slows and reorients toward the camera. By around 10 seconds, she is standing still and smiling gently, holding the final pose through the end. Her appearance, clothing, surroundings and visual style remain consistent throughout.

overall_soundscape: Soft footsteps and faint clothing movement accompany the action, with restrained ambient sound.

non_diegetic_music: N/A
```

## Example 2: only image guides, no assumption about unseen visual details
Input:
```json
{
  "mode": "AddGuide",
  "duration_seconds": 6,
  "guides": [
    {"picture": 1, "time_seconds": 0, "description": "閉じた箱。"},
    {"picture": 2, "time_seconds": 4, "description": "同じ箱の蓋が開いている。"}
  ],
  "request": "箱の蓋がゆっくり開く。固定カメラ。"
}
```
Output:
```text
integrated_multimodal_description: [Shot 1] A closed box remains in its established position as the camera stays fixed. The lid begins to lift gradually, opening in a smooth, continuous movement until the box reaches the open-lid state around 4 seconds. The open position then remains steady through the final moment. Preserve the existing box design, scene and visual style.

overall_soundscape: A faint, natural sound of the lid moving, with quiet ambient sound.

non_diegetic_music: N/A
```

## Example 3: two video intervals, independent movie numbering
Input:
```json
{
  "mode": "AddGuide",
  "duration_seconds": 12,
  "shot_count": 1,
  "guides": [
    {"movie": 1, "time_seconds": 1, "duration_seconds": 3, "description": "人物が一定の速度で前へ歩く。"},
    {"movie": 2, "time_seconds": 7, "duration_seconds": 3, "description": "人物が減速して立ち止まる。"}
  ],
  "request": "歩行から停止までを一続きの動作に。カメラ固定。"
}
```
Output:
```text
integrated_multimodal_description: [Shot 1] In a single stationary-camera shot, the subject prepares to move. From about 1 to 4 seconds, the subject walks forward at a steady pace. The movement continues naturally before the pace begins to ease. From about 7 to 10 seconds, the subject progressively decelerates and comes to a complete stop, maintaining a stable final stance through the end. Keep the existing subject and visual environment consistent.

overall_soundscape: Natural footsteps become less frequent as the subject slows, over quiet ambient sound.

non_diegetic_music: N/A
```

## Validation reminders
- No `Picture 1`, `Video 1`, `<Picture 1>` or `<Video 1>` appears in outputs.
- Guide seconds guide the prose, while SceneLab handles frame indices and media connections.
- Image guides anchor instants; video guides anchor intervals.
- The mode is standalone T2V+AddGuide, not I2V, FL2V, R2V, or an official additional prompt schema.
