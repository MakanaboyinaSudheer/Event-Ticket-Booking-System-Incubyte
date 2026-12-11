import { useCallback, useEffect, useRef, useState } from "react";
import { checkInTicket } from "../api/ticketing.js";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import Input from "../components/Input.jsx";

export default function ScannerPage() {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [cameraEnabled, setCameraEnabled] = useState(false);
  const [cameraError, setCameraError] = useState(null);
  const [ticketPublicId, setTicketPublicId] = useState("");
  const [eventId, setEventId] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    return () => {
      for (const track of streamRef.current?.getTracks() ?? []) {
        track.stop();
      }
    };
  }, []);

  async function startCamera() {
    setCameraError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError("Camera access is not available in this browser.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraEnabled(true);
    } catch (err) {
      setCameraError(err.message ?? "Camera permission was denied.");
    }
  }

  function stopCamera() {
    for (const track of streamRef.current?.getTracks() ?? []) {
      track.stop();
    }
    streamRef.current = null;
    setCameraEnabled(false);
  }

  const validateTicket = useCallback(
    async (ticketId) => {
      if (!ticketId.trim() || !eventId) return;
      setPending(true);
      setError(null);
      setResult(null);
      try {
        const response = await checkInTicket(ticketId.trim(), Number(eventId));
        setResult(response);
        setTicketPublicId(ticketId.trim());
      } catch (err) {
        setError(err.message ?? "Could not validate ticket.");
      } finally {
        setPending(false);
      }
    },
    [eventId],
  );

  async function handleSubmit(event) {
    event.preventDefault();
    await validateTicket(ticketPublicId);
  }

  useEffect(() => {
    if (!cameraEnabled || !("BarcodeDetector" in window)) return undefined;
    const detector = new window.BarcodeDetector({ formats: ["qr_code"] });
    let cancelled = false;
    const interval = window.setInterval(async () => {
      if (!videoRef.current || cancelled) return;
      try {
        const codes = await detector.detect(videoRef.current);
        if (codes.length > 0) {
          await validateTicket(codes[0].rawValue);
        }
      } catch {
        // A frame may be temporarily unavailable while the camera starts.
      }
    }, 750);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [cameraEnabled, eventId, validateTicket]);

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          Ticket Scanner
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Scan a QR code or enter the ticket reference manually.
        </p>
      </div>
      <Card className="p-6">
        <div className="space-y-4">
          <Input
            label="Event ID"
            type="number"
            min="1"
            value={eventId}
            onChange={(e) => setEventId(e.target.value)}
          />
          <video
            ref={videoRef}
            muted
            playsInline
            className={`aspect-video w-full rounded-lg bg-slate-950 ${
              cameraEnabled ? "block" : "hidden"
            }`}
          />
          {cameraError ? (
            <p role="alert" className="text-sm font-medium text-rose-600">
              {cameraError}
            </p>
          ) : null}
          <div className="flex gap-2">
            {!cameraEnabled ? (
              <Button type="button" onClick={startCamera}>
                Start camera
              </Button>
            ) : (
              <Button type="button" variant="secondary" onClick={stopCamera}>
                Stop camera
              </Button>
            )}
          </div>
          <form onSubmit={handleSubmit} className="space-y-4 border-t pt-4">
            <Input
              label="Ticket reference"
              value={ticketPublicId}
              onChange={(e) => setTicketPublicId(e.target.value)}
            />
            {error ? (
              <p role="alert" className="text-sm font-medium text-rose-600">
                {error}
              </p>
            ) : null}
            {result ? (
              <p role="status" className="text-sm font-semibold">
                {result.outcome}
              </p>
            ) : null}
            <Button type="submit" disabled={pending}>
              {pending ? "Checking..." : "Validate ticket"}
            </Button>
          </form>
        </div>
      </Card>
    </div>
  );
}
