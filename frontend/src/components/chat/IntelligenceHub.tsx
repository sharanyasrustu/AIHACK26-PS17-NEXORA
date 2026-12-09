import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Bot,
  Check,
  Download,
  ExternalLink,
  Loader2,
  Maximize2,
  Mic,
  Minimize2,
  Pause,
  Play,
  RotateCcw,
  Send,
  Square,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { api } from "../../services/api";
import { useAuth } from "../../context/AuthContext";
import type { ChatMessageItem, ChatProfile } from "../../types";
import { LanguageBadge, PriorityBadge, StatusBadge } from "../common/Badges";

interface Props {
  embedded?: boolean;
}

interface TTSSegment {
  text: string;
  language: string;
  bcp47_lang: string;
}

export function IntelligenceHub({ embedded = false }: Props) {
  const { user } = useAuth();
  const [open, setOpen] = useState(embedded);
  const [expanded, setExpanded] = useState(embedded);
  const [profile, setProfile] = useState<ChatProfile | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [input, setInput] = useState("");
  const [prefLang, setPrefLang] = useState<"auto" | "en" | "te">("auto");
  const [sending, setSending] = useState(false);

  // Voice & TTS state
  const [recording, setRecording] = useState(false);
  const [processingAudio, setProcessingAudio] = useState(false);
  const [transcriptPreview, setTranscriptPreview] = useState<string | null>(null);
  const [transcriptLang, setTranscriptLang] = useState<string>("en");
  const [transcriptMeta, setTranscriptMeta] = useState<string | null>(null);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [speakingMsgId, setSpeakingMsgId] = useState<number | null>(null);
  const [speechPaused, setSpeechPaused] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [availableVoices, setAvailableVoices] = useState<SpeechSynthesisVoice[]>([]);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const speechRecRef = useRef<any>(null);
  const liveDictationRef = useRef<string>("");
  const abortFlagRef = useRef(false);
  const speechCancelledRef = useRef(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const loadVoices = () => {
      const v = window.speechSynthesis.getVoices();
      if (v.length > 0) setAvailableVoices(v);
    };
    loadVoices();
    window.speechSynthesis.onvoiceschanged = loadVoices;
    return () => {
      window.speechSynthesis.onvoiceschanged = null;
    };
  }, []);

  useEffect(() => {
    setSessionId(null);
    setMessages([]);
    setTranscriptPreview(null);
    api
      .getChatProfile()
      .then((p) => {
        setProfile(p);
        setMessages([
          {
            message_id: -1,
            sender: "assistant",
            message_text: p.greeting,
            detected_language: "en",
            created_at: new Date().toISOString(),
          },
        ]);
      })
      .catch(() => {});
  }, [user?.id, user?.role, user?.department_id]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, open, transcriptPreview]);

  const stopSpeaking = () => {
    speechCancelledRef.current = true;
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeakingMsgId(null);
    setSpeechPaused(false);
  };

  const togglePauseSpeech = () => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    if (window.speechSynthesis.paused) {
      window.speechSynthesis.resume();
      setSpeechPaused(false);
    } else if (window.speechSynthesis.speaking) {
      window.speechSynthesis.pause();
      setSpeechPaused(true);
    }
  };

  const speakMessage = (msg: ChatMessageItem) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setVoiceError("Browser text-to-speech is unavailable on this device. Response shown as text.");
      return;
    }

    stopSpeaking();
    speechCancelledRef.current = false;

    const voices =
      availableVoices.length > 0 ? availableVoices : window.speechSynthesis.getVoices();
    const teluguVoice = voices.find((v) => v.lang.toLowerCase().startsWith("te"));
    const englishVoice =
      voices.find((v) => v.lang.toLowerCase() === "en-in") ||
      voices.find((v) => v.lang.toLowerCase().startsWith("en"));

    const segments: TTSSegment[] =
      msg.structured_payload?.tts_segments && msg.structured_payload.tts_segments.length > 0
        ? msg.structured_payload.tts_segments
        : [
            {
              text: msg.message_text.replace(/\*\*/g, ""),
              language: /[\u0C00-\u0C7F]/.test(msg.message_text) ? "te" : "en",
              bcp47_lang: /[\u0C00-\u0C7F]/.test(msg.message_text) ? "te-IN" : "en-IN",
            },
          ];

    // Strict rule: never speak Telugu text with an English voice or English text with a Telugu voice
    const speakable: { text: string; voice: SpeechSynthesisVoice; lang: string }[] = [];
    let skippedTelugu = false;

    for (const seg of segments) {
      const clean = seg.text.replace(/\*\*/g, "").trim();
      if (!clean) continue;
      if (seg.language === "te") {
        if (teluguVoice) {
          speakable.push({ text: clean, voice: teluguVoice, lang: teluguVoice.lang });
        } else {
          skippedTelugu = true;
        }
      } else {
        if (englishVoice) {
          speakable.push({ text: clean, voice: englishVoice, lang: englishVoice.lang });
        }
      }
    }

    if (skippedTelugu && speakable.length === 0) {
      setVoiceError(
        "No Telugu TTS voice is installed on this browser/OS — displaying Telugu text instead of using an English voice."
      );
      return;
    }
    if (skippedTelugu) {
      setVoiceError(
        "Telugu device voice unavailable — Telugu parts are displayed as text while English segments play."
      );
    }
    if (speakable.length === 0) return;

    setSpeakingMsgId(msg.message_id);
    setSpeechPaused(false);

    let idx = 0;
    const playNext = () => {
      if (speechCancelledRef.current || idx >= speakable.length) {
        setSpeakingMsgId(null);
        setSpeechPaused(false);
        return;
      }
      const item = speakable[idx++];
      const utter = new SpeechSynthesisUtterance(item.text);
      utter.voice = item.voice;
      utter.lang = item.lang;
      utter.rate = 1.0;
      utter.pitch = 1.0;
      utter.onend = () => playNext();
      utter.onerror = () => {
        setSpeakingMsgId(null);
        setSpeechPaused(false);
      };
      window.speechSynthesis.speak(utter);
    };

    playNext();
  };

  const sendMessage = async (textToSend: string, confirmAction?: boolean) => {
    const clean = textToSend.trim();
    if (!clean || sending) return;
    setVoiceError(null);
    setSending(true);
    abortFlagRef.current = false;

    try {
      const turn = await api.sendChatMessage({
        message: clean,
        session_id: sessionId,
        preferred_language: prefLang,
        confirm_action: confirmAction,
      });
      if (abortFlagRef.current) return;
      setSessionId(turn.session_id);
      setInput("");
      setTranscriptPreview(null);
      setMessages((prev) => [...prev, turn.user_message, turn.assistant_message]);

      if (voiceEnabled) {
        speakMessage(turn.assistant_message);
      }
    } catch (err) {
      setVoiceError(err instanceof Error ? err.message : "Failed to process message.");
    } finally {
      setSending(false);
    }
  };

  const startRecording = async () => {
    setVoiceError(null);
    setTranscriptPreview(null);
    liveDictationRef.current = "";

    const SpeechRec =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (SpeechRec) {
      try {
        const rec = new SpeechRec();
        rec.continuous = true;
        rec.interimResults = true;
        rec.lang = prefLang === "te" ? "te-IN" : "en-IN";
        rec.onresult = (evt: any) => {
          let text = "";
          for (let i = 0; i < evt.results.length; i++) {
            text += evt.results[i][0].transcript + " ";
          }
          liveDictationRef.current = text.trim();
        };
        rec.onerror = () => {};
        rec.start();
        speechRecRef.current = rec;
      } catch {
        speechRecRef.current = null;
      }
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      setVoiceError("Microphone access is unavailable in this browser. Please type your message.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        if (speechRecRef.current) {
          try {
            speechRecRef.current.stop();
          } catch {}
        }
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        if (chunksRef.current.length === 0 && !liveDictationRef.current) return;

        setProcessingAudio(true);
        try {
          const res = await api.transcribeVoice({
            audioBlob: blob,
            clientTranscript: liveDictationRef.current || undefined,
          });
          setTranscriptPreview(res.transcription);
          setTranscriptLang(res.detected_language);
          setTranscriptMeta(
            `${Math.round((res.language_confidence || 0) * 100)}% conf • ${res.stt_backend}`
          );
          if (res.warning) setVoiceError(res.warning);
        } catch (err) {
          if (liveDictationRef.current) {
            setTranscriptPreview(liveDictationRef.current);
            setTranscriptLang("en");
            setTranscriptMeta("Browser speech preview");
          } else {
            setVoiceError(
              err instanceof Error
                ? err.message
                : "Audio transcription failed. Please repeat or type your message."
            );
          }
        } finally {
          setProcessingAudio(false);
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      setVoiceError("Microphone permission denied. You can continue using text chat.");
    }
  };

  const stopRecording = () => {
    setRecording(false);
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
  };

  const cancelRecording = () => {
    chunksRef.current = [];
    liveDictationRef.current = "";
    setRecording(false);
    if (speechRecRef.current) {
      try {
        speechRecRef.current.stop();
      } catch {}
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.onstop = null;
      mediaRecorderRef.current.stream.getTracks().forEach((t) => t.stop());
      mediaRecorderRef.current.stop();
    }
  };

  const clearConversation = async () => {
    stopSpeaking();
    if (sessionId) {
      await api.deleteChatSession(sessionId).catch(() => {});
    }
    setSessionId(null);
    setTranscriptPreview(null);
    if (profile) {
      setMessages([
        {
          message_id: -1,
          sender: "assistant",
          message_text: profile.greeting,
          detected_language: "en",
          created_at: new Date().toISOString(),
        },
      ]);
    }
  };

  if (!embedded && !open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="fixed bottom-5 right-5 z-40 flex items-center gap-2.5 px-4 py-3 rounded-full bg-[#101B2D] hover:bg-[#243449] text-white shadow-lg border border-[#3B516E] transition-all"
        aria-label="Open VYORA Intelligence Hub"
      >
        <div className="w-7 h-7 rounded-full bg-[#21A6A0] flex items-center justify-center">
          <Bot className="w-4 h-4 text-white" />
        </div>
        <div className="text-left pr-1">
          <div className="text-xs font-bold leading-tight">
            {profile?.assistant_name || "VYORA Intelligence Hub"}
          </div>
          <div className="text-[10px] text-[#A9BCD3]">Auto-Lang Voice &amp; AI</div>
        </div>
      </button>
    );
  }

  const containerClass = embedded
    ? "w-full h-[calc(100vh-11rem)] min-h-[560px] bg-white rounded-xl border border-[#E7EBF0] shadow-sm flex flex-col overflow-hidden"
    : `fixed z-50 bg-white border border-[#E7EBF0] shadow-2xl flex flex-col overflow-hidden transition-all ${
        expanded
          ? "inset-4 rounded-xl"
          : "bottom-5 right-5 w-[440px] max-w-[calc(100vw-2rem)] h-[620px] max-h-[calc(100vh-3rem)] rounded-2xl"
      }`;

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: 12 }}
        className={containerClass}
      >
        {/* Header */}
        <div className="bg-[#101B2D] text-white px-4 py-3 flex items-center justify-between border-b border-[#243449]">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#21A6A0] flex items-center justify-center">
              <Bot className="w-4 h-4 text-white" />
            </div>
            <div>
              <div className="text-sm font-bold leading-tight">
                {profile?.assistant_name || "VYORA Intelligence Hub"}
              </div>
              <div className="flex items-center gap-1.5 text-[11px] text-[#A9BCD3]">
                <span className="w-2 h-2 rounded-full bg-emerald-400" />
                <span>{sending ? "Querying live database..." : "Auto Language Detection Active"}</span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1">
            <select
              value={prefLang}
              onChange={(e) => setPrefLang(e.target.value as "auto" | "en" | "te")}
              className="bg-[#243449] text-white text-[11px] px-2 py-1 rounded border border-[#3B516E]"
              title="Automatic per-message detection or manual override"
            >
              <option value="auto">Auto-Detect (EN/TE)</option>
              <option value="en">Force English</option>
              <option value="te">Force Telugu (తెలుగు)</option>
            </select>
            <button
              onClick={() => {
                if (voiceEnabled) stopSpeaking();
                setVoiceEnabled(!voiceEnabled);
              }}
              className="p-1.5 rounded hover:bg-[#243449]"
              title={voiceEnabled ? "Mute voice responses" : "Enable voice responses"}
            >
              {voiceEnabled ? <Volume2 className="w-4 h-4 text-[#21A6A0]" /> : <VolumeX className="w-4 h-4 text-[#94A3B8]" />}
            </button>
            <button
              onClick={clearConversation}
              className="p-1.5 rounded hover:bg-[#243449]"
              title="Clear conversation"
            >
              <Trash2 className="w-4 h-4 text-[#CBD5E1]" />
            </button>
            {!embedded && (
              <>
                <button
                  onClick={() => setExpanded(!expanded)}
                  className="p-1.5 rounded hover:bg-[#243449]"
                  title={expanded ? "Collapse" : "Expand"}
                >
                  {expanded ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
                </button>
                <button
                  onClick={() => {
                    stopSpeaking();
                    setOpen(false);
                  }}
                  className="p-1.5 rounded hover:bg-[#243449]"
                  title="Minimize"
                >
                  <X className="w-4 h-4" />
                </button>
              </>
            )}
          </div>
        </div>

        {/* Messages */}
        <div ref={scrollRef} className="flex-1 overflow-y-auto p-4 space-y-4 bg-[#F7F8FA]">
          {messages.map((msg) => {
            const isUser = msg.sender === "user";
            const payload = msg.structured_payload;
            const isSpeakingThis = speakingMsgId === msg.message_id;

            return (
              <div
                key={`${msg.message_id}-${msg.created_at}`}
                className={`flex flex-col ${isUser ? "items-end" : "items-start"}`}
              >
                <div
                  className={`max-w-[92%] rounded-xl px-4 py-3 text-sm shadow-sm ${
                    isUser
                      ? "bg-[#101B2D] text-white"
                      : "bg-white text-[#101B2D] border border-[#E7EBF0]"
                  }`}
                >
                  <div className="whitespace-pre-wrap leading-relaxed">{msg.message_text}</div>

                  {!isUser && payload && (
                    <div className="mt-3 space-y-3">
                      {payload.date_range_applied?.label && (
                        <div className="text-[11px] font-medium text-[#5579A6]">
                          Date range applied: <strong>{payload.date_range_applied.label}</strong>
                          {payload.date_range_applied.start && ` (${payload.date_range_applied.start} to ${payload.date_range_applied.end})`}
                        </div>
                      )}

                      {payload.summary_cards && payload.summary_cards.length > 0 && (
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                          {payload.summary_cards.map((c) => (
                            <div
                              key={c.label}
                              className="p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]"
                            >
                              <div className="text-[10px] text-[#5579A6] font-medium">{c.label}</div>
                              <div className="text-sm font-bold text-[#101B2D] truncate">{c.value}</div>
                            </div>
                          ))}
                        </div>
                      )}

                      {payload.chart_data && payload.chart_data.length > 0 && (
                        <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                          {payload.chart_title && (
                            <div className="text-xs font-bold text-[#101B2D] mb-2">
                              {payload.chart_title}
                            </div>
                          )}
                          <div className="h-44 w-full">
                            <ResponsiveContainer width="100%" height="100%">
                              {payload.chart_type === "line" ? (
                                <LineChart data={payload.chart_data}>
                                  <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                                  <XAxis dataKey={payload.chart_data[0].month ? "month" : "name"} tick={{ fontSize: 10 }} />
                                  <YAxis tick={{ fontSize: 10 }} />
                                  <Tooltip />
                                  <Line type="monotone" dataKey="total" stroke="#21A6A0" strokeWidth={2} />
                                  {payload.chart_data[0].resolved !== undefined && (
                                    <Line type="monotone" dataKey="resolved" stroke="#101B2D" strokeWidth={2} />
                                  )}
                                </LineChart>
                              ) : (
                                <BarChart data={payload.chart_data}>
                                  <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                                  <XAxis dataKey={payload.chart_data[0].month ? "month" : "name"} tick={{ fontSize: 10 }} />
                                  <YAxis tick={{ fontSize: 10 }} />
                                  <Tooltip />
                                  <Bar
                                    dataKey={payload.chart_data[0].total !== undefined ? "total" : "pending"}
                                    fill="#101B2D"
                                    radius={[3, 3, 0, 0]}
                                  />
                                  {payload.chart_data[0].resolved !== undefined && (
                                    <Bar dataKey="resolved" fill="#21A6A0" radius={[3, 3, 0, 0]} />
                                  )}
                                </BarChart>
                              )}
                            </ResponsiveContainer>
                          </div>
                        </div>
                      )}

                      {payload.table_rows && payload.table_rows.length > 0 && (
                        <div className="overflow-x-auto rounded-lg border border-[#E7EBF0]">
                          <table className="w-full text-xs text-left">
                            <thead className="bg-[#F7F8FA] text-[#5579A6]">
                              <tr>
                                {payload.table_rows[0].tracking_id ? (
                                  <>
                                    <th className="px-2.5 py-2">ID</th>
                                    <th className="px-2.5 py-2">Subject / Locality</th>
                                    <th className="px-2.5 py-2">Priority</th>
                                    <th className="px-2.5 py-2">Status</th>
                                  </>
                                ) : (
                                  Object.keys(payload.table_rows[0])
                                    .slice(0, 4)
                                    .map((k) => (
                                      <th key={k} className="px-2.5 py-2 capitalize">
                                        {k.replace(/_/g, " ")}
                                      </th>
                                    ))
                                )}
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-[#E7EBF0]">
                              {payload.table_rows.slice(0, 6).map((row, idx) => (
                                <tr key={idx}>
                                  {row.tracking_id ? (
                                    <>
                                      <td className="px-2.5 py-2 font-semibold text-[#21A6A0] whitespace-nowrap">
                                        <Link
                                          to={`/track?id=${encodeURIComponent(row.tracking_id)}`}
                                          className="inline-flex items-center gap-1 hover:underline"
                                        >
                                          {row.tracking_id}
                                          <ExternalLink className="w-3 h-3" />
                                        </Link>
                                      </td>
                                      <td className="px-2.5 py-2">
                                        <div className="font-medium text-[#101B2D]">{row.subject}</div>
                                        <div className="text-[11px] text-[#5579A6]">{row.locality}</div>
                                      </td>
                                      <td className="px-2.5 py-2">
                                        <PriorityBadge priority={row.priority} />
                                      </td>
                                      <td className="px-2.5 py-2">
                                        <StatusBadge status={row.status} />
                                      </td>
                                    </>
                                  ) : (
                                    Object.keys(payload.table_rows![0])
                                      .slice(0, 4)
                                      .map((k) => (
                                        <td key={k} className="px-2.5 py-2">
                                          {String(row[k] ?? "—")}
                                        </td>
                                      ))
                                  )}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}

                      {payload.recommendations && payload.recommendations.length > 0 && (
                        <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-950 space-y-1">
                          {payload.recommendations.map((rec, i) => (
                            <div key={i}>• {rec}</div>
                          ))}
                        </div>
                      )}

                      {payload.report_downloads && payload.report_downloads.length > 0 && (
                        <div className="flex flex-wrap gap-2">
                          {payload.report_downloads.map((dl) => (
                            <button
                              key={dl.url}
                              onClick={() =>
                                api.downloadProtectedUrl(dl.url, `vyora_report.${dl.format}`)
                              }
                              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#101B2D] text-white text-xs font-semibold hover:bg-[#243449]"
                            >
                              <Download className="w-3.5 h-3.5 text-[#21A6A0]" />
                              {dl.label}
                            </button>
                          ))}
                        </div>
                      )}

                      {payload.pending_confirmation && (
                        <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#21A6A0] space-y-2">
                          <div className="text-xs font-bold text-[#101B2D]">
                            {payload.pending_confirmation.title}
                          </div>
                          <div className="text-xs text-[#243449]">
                            {payload.pending_confirmation.summary}
                          </div>
                          <div className="flex gap-2">
                            <button
                              onClick={() => sendMessage("Confirm", true)}
                              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#21A6A0] text-white text-xs font-semibold"
                            >
                              <Check className="w-3.5 h-3.5" /> Confirm
                            </button>
                            <button
                              onClick={() => sendMessage("Cancel", false)}
                              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-zinc-200 text-zinc-800 text-xs font-semibold"
                            >
                              <X className="w-3.5 h-3.5" /> Cancel
                            </button>
                          </div>
                        </div>
                      )}

                      {payload.xai_notes && (
                        <div className="text-[11px] text-[#5579A6] bg-[#F7F8FA] p-2 rounded border border-[#E7EBF0]">
                          <strong>AI Reasoning:</strong> {payload.xai_notes}
                        </div>
                      )}

                      {payload.data_limitation_note && (
                        <div className="text-[11px] text-[#5579A6] italic">
                          {payload.data_limitation_note}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Footer metadata + Play / Pause / Replay controls */}
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[10px] opacity-80">
                    <span>{new Date(msg.created_at).toLocaleTimeString()}</span>
                    <div className="flex items-center gap-2">
                      {msg.message_id !== -1 && <LanguageBadge lang={msg.detected_language} />}
                      {!isUser && (
                        <div className="inline-flex items-center gap-1.5">
                          {isSpeakingThis ? (
                            <>
                              <button
                                onClick={togglePauseSpeech}
                                className="inline-flex items-center gap-0.5 text-[#21A6A0] font-semibold"
                                title={speechPaused ? "Resume" : "Pause"}
                              >
                                {speechPaused ? <Play className="w-3 h-3" /> : <Pause className="w-3 h-3" />}
                                <span>{speechPaused ? "Resume" : "Pause"}</span>
                              </button>
                              <button
                                onClick={stopSpeaking}
                                className="inline-flex items-center gap-0.5 text-red-600 font-semibold"
                                title="Stop playback"
                              >
                                <Square className="w-3 h-3" />
                              </button>
                            </>
                          ) : (
                            <button
                              onClick={() => speakMessage(msg)}
                              className="inline-flex items-center gap-1 hover:text-[#21A6A0]"
                              title="Play voice response"
                            >
                              <Play className="w-3 h-3" />
                              <span>Play</span>
                            </button>
                          )}
                          <button
                            onClick={() => speakMessage(msg)}
                            className="inline-flex items-center gap-0.5 hover:text-[#21A6A0]"
                            title="Replay voice response"
                          >
                            <RotateCcw className="w-3 h-3" />
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Suggested Queries */}
        {profile && profile.suggested_queries.length > 0 && (
          <div className="px-3 py-2 bg-white border-t border-[#E7EBF0] flex flex-wrap gap-1.5">
            {profile.suggested_queries.map((q) => (
              <button
                key={q}
                onClick={() => sendMessage(q)}
                className="px-2.5 py-1 rounded-full bg-[#F7F8FA] hover:bg-[#E7EBF0] border border-[#E7EBF0] text-[11px] font-medium text-[#243449]"
              >
                {q}
              </button>
            ))}
          </div>
        )}

        {/* Editable Voice Transcription Preview with Detected Language Badge */}
        {transcriptPreview !== null && (
          <div className="px-3 py-2 bg-teal-50 border-t border-teal-200 space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold text-teal-900">
              <div className="flex items-center gap-2">
                <span>Recognized Speech:</span>
                <LanguageBadge lang={transcriptLang} />
                {transcriptMeta && <span className="text-[10px] text-teal-700">{transcriptMeta}</span>}
              </div>
              <button onClick={() => setTranscriptPreview(null)} className="text-teal-700 hover:underline">
                Discard
              </button>
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                value={transcriptPreview}
                onChange={(e) => setTranscriptPreview(e.target.value)}
                className="flex-1 px-2.5 py-1.5 rounded border border-teal-300 bg-white text-xs"
              />
              <button
                onClick={() => sendMessage(transcriptPreview)}
                className="px-3 py-1.5 rounded bg-[#21A6A0] text-white text-xs font-semibold"
              >
                Send
              </button>
            </div>
          </div>
        )}

        {voiceError && (
          <div className="px-3 py-1.5 bg-amber-50 border-t border-amber-200 text-[11px] text-amber-900 flex justify-between gap-2">
            <span>{voiceError}</span>
            <button onClick={() => setVoiceError(null)} className="font-semibold">
              ×
            </button>
          </div>
        )}

        {/* Input Bar */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage(input);
          }}
          className="p-3 bg-white border-t border-[#E7EBF0] flex items-center gap-2"
        >
          {!recording ? (
            <button
              type="button"
              onClick={startRecording}
              disabled={processingAudio}
              className="p-2.5 rounded-lg bg-[#F7F8FA] hover:bg-[#E7EBF0] border border-[#E7EBF0] text-[#101B2D]"
              title="Speak in Telugu, English, or Telugu-English mixed"
            >
              {processingAudio ? (
                <Loader2 className="w-4 h-4 animate-spin text-[#21A6A0]" />
              ) : (
                <Mic className="w-4 h-4 text-[#21A6A0]" />
              )}
            </button>
          ) : (
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={stopRecording}
                className="px-2.5 py-2 rounded-lg bg-red-600 text-white text-xs font-semibold inline-flex items-center gap-1 animate-pulse"
                title="Stop recording"
              >
                <Square className="w-3.5 h-3.5" /> Stop
              </button>
              <button
                type="button"
                onClick={cancelRecording}
                className="p-2 rounded-lg bg-zinc-200 text-zinc-700 text-xs"
                title="Cancel recording"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Speak or type in Telugu, English, or Tanglish..."
            className="flex-1 px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm focus:outline-none focus:border-[#21A6A0]"
          />

          {sending ? (
            <button
              type="button"
              onClick={() => {
                abortFlagRef.current = true;
                setSending(false);
              }}
              className="p-2.5 rounded-lg bg-red-50 text-red-600 border border-red-200"
              title="Stop generation"
            >
              <Square className="w-4 h-4" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              className="p-2.5 rounded-lg bg-[#21A6A0] hover:bg-[#1B8E89] disabled:opacity-50 text-white"
              title="Send message"
            >
              <Send className="w-4 h-4" />
            </button>
          )}
        </form>
      </motion.div>
    </AnimatePresence>
  );
}
