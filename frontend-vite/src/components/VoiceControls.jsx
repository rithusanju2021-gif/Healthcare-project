import { Pause, Play, RotateCcw, Square, Volume2 } from "lucide-react";

export function VoiceControls({
  isActive,
  isPaused,
  onPlay,
  onPause,
  onResume,
  onStop,
  onReplay,
}) {
  return (
    <div className="row" style={{ gap: ".2rem" }} role="group" aria-label="Voice playback controls">
      {!isActive ? (
        <button type="button" className="msg-action-btn" onClick={onPlay} aria-label="Read aloud">
          <Volume2 size={13} aria-hidden="true" /> Read Aloud
        </button>
      ) : (
        <>
          {isPaused ? (
            <button type="button" className="msg-action-btn" onClick={onResume} aria-label="Resume voice">
              <Play size={13} aria-hidden="true" /> Resume
            </button>
          ) : (
            <button type="button" className="msg-action-btn" onClick={onPause} aria-label="Pause voice">
              <Pause size={13} aria-hidden="true" /> Pause
            </button>
          )}
          <button type="button" className="msg-action-btn" onClick={onStop} aria-label="Stop voice">
            <Square size={12} aria-hidden="true" /> Stop
          </button>
        </>
      )}
      <button type="button" className="msg-action-btn" onClick={onReplay} aria-label="Replay voice" title="Replay">
        <RotateCcw size={12} aria-hidden="true" />
      </button>
    </div>
  );
}
