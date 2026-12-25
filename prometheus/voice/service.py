"""Connects the listening loop to Prometheus: spoken commands go to a "Voice" chat and the answer is spoken back."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from prometheus.voice.engines import VoiceModels

ANSWER_WAIT = 300          # seconds to wait for a spoken command's answer


class VoiceService:
    def __init__(self, services, folder: Path):
        self.services = services
        self.models = VoiceModels(folder, getattr(services.settings, "voice_speech", "fast"))
        self.loop = None
        self.progress = ""
        self.downloading = False
        self.error = ""
        self._lock = threading.Lock()
        from prometheus.voice.act import SpokenGate

        self.gate = SpokenGate(services)
        from prometheus.voice.training import ProfileStore, Trainer

        self.profiles = ProfileStore(folder)
        self.trainer = Trainer(self)
        self.profile = self.profiles.load()
        from prometheus.voice.text import set_learned

        set_learned(self.profile)

    def apply_profile(self, profile: dict | None) -> None:
        """Use (or, with None, stop using) what training learned about the owner's voice."""
        from prometheus.voice.text import set_learned
        from prometheus.voice.training import thresholds

        self.profile = profile
        set_learned(profile)
        spotter = getattr(self.loop, "spotter", None)
        if spotter is not None:
            t = thresholds(profile)
            from prometheus.voice.engines import BURST_MAX

            spotter.loud_min = t.get("loud", 500.0)
            spotter.burst_max = t.get("burst_max", BURST_MAX)

    # -- what the screen shows ----------------------------------------------------------
    def state(self) -> str:
        if self.loop is not None:
            return self.loop.state
        if self.downloading:
            return "setup"
        if self.error:
            return "error"
        return "off"

    def describe(self) -> dict:
        return {"state": self.state(), "progress": self.progress, "error": self.error,
                "missing": self.models.missing(), "packages": self.models.packages_missing(),
                "heard": getattr(self.loop, "last_heard", "") if self.loop else "",
                "timing": getattr(self.loop, "last_timing", {}) if self.loop else {},
                "speech": self.models.speech, "engine": self.engine(),
                "heard_by": getattr(getattr(self.loop, "transcriber", None), "last_engine", "") if self.loop else ""}

    # -- starting and stopping ------------------------------------------------------------
    def ready(self) -> bool:
        """Models downloaded and packages installed: voice can start without a download (checked at most once a
        minute, as page loads ask for it)."""
        import time as _time

        now = _time.monotonic()
        last = getattr(self, "_ready_at", None)
        if last is None or now - last > 60:          # always the first time (the clock can be small after boot)
            try:
                self._ready = not self.models.missing() and not self.models.packages_missing()
            except Exception:
                self._ready = False
            self._ready_at = now
        return self._ready

    def start_if_enabled(self) -> None:
        if self.services.settings.voice_enabled:
            from prometheus.runtime import start_job

            start_job("voice_start", "Voice service start", self.start, kwargs={"only_if_enabled": True},
                      name="prometheus-voice-start")

    def start(self, only_if_enabled: bool = False) -> bool:
        with self._lock:
            ks = getattr(self.services, "killswitch", None)
            if ks is not None and ks.is_set:          # Stop all: the microphone stays off until Resume
                self.error = "Everything is stopped. Press Resume to use voice again."
                return False
            if only_if_enabled and not self.services.settings.voice_enabled:
                return False                          # switched off while it was starting
            if self.loop is not None:
                return True
            self.models.speech = getattr(self.services.settings, "voice_speech", self.models.speech)
            packages = self.models.packages_missing()
            if packages:
                self.error = "Voice needs a few extra parts. Run the Prometheus installer again (Settings → Voice has the command to copy), then reopen Prometheus."
                return False
            if self.models.missing():
                if not self.downloading:                 # e.g. the new voice after an update: fetch it by itself
                    self.download()
                self.error = "Getting the voice ready (downloading)…"
                return False
            try:
                from prometheus.voice.audio import Microphone
                from prometheus.voice.engines import KokoroSpeaker, Transcriber, WakeSpotter
                from prometheus.voice.loop import VoiceLoop

                s = self.services.settings
                transcriber = Transcriber(self.models)
                command_tr = (Transcriber(self.models, command=True)
                              if self.models.command_whisper != self.models.whisper else transcriber)
                key = self.eleven_key()
                if key:                                    # the local voice is only the fallback: made when needed
                    from prometheus.voice.engines import LazySpeaker

                    models, name = self.models, s.voice_name
                    speaker = LazySpeaker(lambda: KokoroSpeaker(models, name))
                else:
                    speaker = KokoroSpeaker(self.models, s.voice_name)
                if key:
                    # the chatbot-level voice; the local models stay ready as the fallback
                    from prometheus.voice.cloud import ElevenHearing, ElevenSpeaker

                    command_tr = ElevenHearing(key, fallback=command_tr)
                    speaker = ElevenSpeaker(key, getattr(s, "eleven_voice", ""), fallback=speaker)
                clap = None
                if getattr(s, "voice_clap", True):
                    from prometheus.voice.clap import ClapDetector

                    clap = ClapDetector(getattr(s, "clap_sensitivity", 1.0))
                self._speaker = speaker
                loop = VoiceLoop(Microphone(), WakeSpotter(self.models, transcriber), command_tr, speaker,
                                 self.command, log=lambda m: self.services.store.audit("voice", "note", {"text": m}),
                                 clap=clap, on_clap=self.clap_brief)
                loop.barge_in = getattr(s, "voice_barge_in", True)
                loop.followup = self.quiz_running
                loop.start()
                self.loop = loop
                self.apply_profile(self.profile)
            except Exception as e:      # no microphone, broken driver, damaged model…
                from prometheus.voice.audio import MicError

                self.error = str(e) if isinstance(e, MicError) else f"Voice could not start: {type(e).__name__}: {e}"
                return False
            self.loop, self.error = loop, ""
            return True

    def eleven_key(self) -> str:
        """The ElevenLabs key when that voice is chosen (auto: whenever the key is in)."""
        engine = getattr(self.services.settings, "voice_engine", "auto")
        if engine == "local":
            return ""
        from prometheus.voice.cloud import api_key

        return api_key()

    def engine(self) -> str:
        if self.loop is not None:
            return "elevenlabs" if type(self.loop.speaker).__name__ == "ElevenSpeaker" else "local"
        return "elevenlabs" if self.eleven_key() else "local"

    def clap_brief(self) -> str:
        from prometheus.voice.brief import build

        text = build(self.services)
        try:
            self.services.store.add_message(self.voice_chat(), "assistant", text, "voice brief", private=True)
        except Exception:
            pass
        return text

    def restart(self, wait: bool = False) -> None:
        """Start listening again with new settings. In the background by default: loading the speech models takes
        a while, and the Settings page shouldn't hang meanwhile."""
        if self.loop is None:
            return

        def again():
            try:
                self.stop()
                self.start()
            except Exception as e:
                self.error = f"Voice could not restart: {type(e).__name__}: {e}"
        if wait:
            again()
        else:
            from prometheus.runtime import start_job

            start_job("voice_restart", "Voice service restart", again, name="prometheus-voice-restart")

    def stop(self) -> None:
        with self._lock:
            if self.loop is not None:
                self.loop.stop()
                self.loop = None

    def toggle_mute(self) -> bool:
        if self.loop is None:
            return False
        self.loop.set_muted(not self.loop.muted)
        return self.loop.muted

    # -- setup -----------------------------------------------------------------------------
    def download(self) -> None:
        if self.downloading:
            return

        def work():
            self.downloading, self.error = True, ""
            try:
                self.models.download(progress=lambda text: setattr(self, "progress", text))
            except Exception as e:
                self.error = f"Download failed: {type(e).__name__}: {e}"
            finally:
                self.downloading = False
            if not self.error and self.services.settings.voice_enabled:
                self.start()

        from prometheus.runtime import start_job

        start_job("voice_download", "Download voice models", work, name="prometheus-voice-download")

    # -- a spoken command -----------------------------------------------------------------------
    def quiz_running(self) -> bool:
        from prometheus.agents import study_agent

        try:
            return study_agent.STUDY is not None and study_agent.STUDY.quiz_state(self.voice_chat()) is not None
        except Exception:
            return False

    def voice_chat(self) -> int:
        store = self.services.store
        title = "Voice " + time.strftime("%Y-%m-%d")
        for chat_id, name in store.chats():
            if name == title:
                return chat_id
        chat_id = store.create_chat(title)
        store.rename_chat(chat_id, title, by="user")     # automatic naming leaves it alone
        return chat_id

    def command(self, text: str) -> str:
        """Run a spoken command like a typed one and return the answer to speak (voice/act.py decides first)."""
        store = self.services.store
        chat_id = self.voice_chat()
        echo = self.loop.is_own_echo if self.loop is not None else (lambda t: False)
        quick = self.gate.handle(text, chat_id, own_echo=echo)           # stop, mute, and the one small yes
        if quick is not None:
            return quick
        if chat_id in self.services.running:
            return "I'm still working on the last thing you asked."
        before = len(store.messages(chat_id))
        store.audit("voice", "command", {"chars": len(text)})
        thread = self.services.start_task(chat_id, text, origin="voice")
        thread.join(timeout=ANSWER_WAIT)
        if thread.is_alive():
            return "This is taking a while. I'll put the answer in the Voice chat."
        new = [m for m in store.messages(chat_id)[before:] if m.role == "assistant"]
        said = new[-1].text if new else ""
        return self._spoken_question(chat_id, said)

    def _spoken_question(self, chat_id: int, said: str) -> str:
        """If the task is waiting for a small yes, read it back. Only the quiet kinds can be answered by voice;
        anything else is told to wait on the screen (nothing is approved by a sound that nobody checked)."""
        try:
            asks = self.services.store.asks_for_chat(chat_id)
        except Exception:
            return said
        if not asks:
            return said
        ask = asks[0]
        line = f"{ask.summary}. Say yes or no."
        if self.gate.offer(ask.id, ask.kind, chat_id, line):
            return (said + " " if said else "") + line
        return (said + " " if said else "") + "That needs your OK on the screen."
