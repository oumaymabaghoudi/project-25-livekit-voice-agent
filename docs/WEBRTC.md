# WebRTC and the voice path

## Why WebRTC

WebRTC gives the browser and the agent a low-latency, bidirectional audio path.
LiveKit is the SFU in the middle: the browser publishes microphone audio, the
agent subscribes, and the agent publishes synthesized speech back. The backend
never proxies audio. It only issues a scoped token and handles reservation
state.

## Audio path

```text
Microphone
  -> browser WebRTC encoder (Opus)
  -> LiveKit SFU
  -> agent room input
  -> noise cancellation / audio enhancement
  -> STT (streaming)
  -> turn detector
  -> LLM (streaming)
  -> TTS (streaming)
  -> agent room output
  -> LiveKit SFU
  -> browser decoder
  -> speaker
```

The agent runs the pipeline with `AgentSession`. The frontend uses
`LiveKitRoom` and `RoomAudioRenderer` from `@livekit/components-react`.

## Echo cancellation and noise

The browser requests echo cancellation and noise suppression when it creates
the microphone track. On the agent side, `ai_coustics` audio enhancement runs
with `QUAIL_VF_S` by default. This reduces keyboard, fan, and room noise before
STT.

For a demo, use headphones. Speaker output can be picked up by the microphone
and confuse the turn detector even with echo cancellation enabled.

## Turn-taking and barge-in

- `inference.TurnDetector()` decides when the caller has finished a turn.
- Adaptive interruption handling lets the caller interrupt the agent without
  treating every "uh-huh" as a barge-in.
- The agent must yield quickly when a real interruption happens. Test this in
  audio mode; text simulations do not exercise the audio pipeline.

## The `PREEMPTIVE_TTS` setting

`PREEMPTIVE_TTS` is `false` by default. Enabling it caused fragmented audio in
earlier tests because TTS started before the final text was stable. Keep it off
unless a measured experiment shows a clear latency win without choppy speech.

`PREEMPTIVE_GENERATION_ENABLED` remains `true`: the LLM can start generating
before the end-of-turn decision is final, which reduces latency. The generated
text is still gated by turn handling.

## Latency-sensitive points

| Stage | What to watch |
| --- | --- |
| Capture | Browser device, sample rate, echo cancellation. |
| Network | RTT to LiveKit Cloud, packet loss, jitter. |
| STT | Streaming partials and final transcript delay. |
| Turn detection | How long the agent waits after the caller stops. |
| LLM | Time to first token; prompt size; model choice. |
| TTS | Time to first byte; voice/model; expressive mode. |
| Playback | Browser audio pipeline and output device. |

## Debugging audio problems

1. Confirm the browser joined the room and published a microphone track.
2. Check the agent logs for the job and room name.
3. Use headphones and retry.
4. Run an audio simulation with `--background-noise` or
   `--low-quality-microphone` to reproduce a noisy caller.
5. Compare text-mode behavior with audio-mode behavior. If text passes and audio
   fails, the problem is in STT, turn-taking, or playback, not the LLM logic.

## What text simulations do not test

Text simulations disable STT, TTS, VAD, and audio input/output. They are useful
for tool selection and conversation logic, but they cannot prove:

- transcription accuracy for names, dates, and numbers;
- barge-in behavior;
- perceived latency;
- audio quality or choppy speech.

Use audio simulations or a real browser call for those.
