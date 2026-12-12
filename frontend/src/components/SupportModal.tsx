import { useEffect, useRef, useState } from "react";

interface Props {
  open: boolean;
  onClose: () => void;
}

export default function SupportModal({ open, onClose }: Props) {
  const [form, setForm] = useState({ name: "", email: "", message: "" });
  const [submitted, setSubmitted] = useState(false);
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (open) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
    return () => {
      document.body.style.overflow = "";
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitted(true);
    setTimeout(() => {
      setSubmitted(false);
      setForm({ name: "", email: "", message: "" });
      onClose();
    }, 2000);
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="support-modal" ref={dialogRef} onClick={(e) => e.stopPropagation()}>
        <div className="support-header">
          <div>
            <h2>📞 Support Center</h2>
            <p className="support-subtitle">We're here to help you with any questions or issues.</p>
          </div>
          <button type="button" className="modal-close" onClick={onClose}>×</button>
        </div>

        {submitted ? (
          <div className="support-success">
            <div className="support-success-icon">✅</div>
            <h3>Message Sent!</h3>
            <p>We'll get back to you within 24 hours.</p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="support-form">
            <div className="form-group">
              <label htmlFor="support-name">Name</label>
              <input
                id="support-name"
                type="text"
                required
                placeholder="Your name"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label htmlFor="support-email">Email</label>
              <input
                id="support-email"
                type="email"
                required
                placeholder="you@example.com"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label htmlFor="support-message">Message</label>
              <textarea
                id="support-message"
                required
                rows={4}
                placeholder="How can we help you?"
                value={form.message}
                onChange={(e) => setForm({ ...form, message: e.target.value })}
              />
            </div>
            <button type="submit" className="primary full-width">
              Send Message
            </button>
          </form>
        )}

        <div className="support-footer">
          <div className="support-contact-item">
            <span className="support-icon">📧</span>
            <div>
              <strong>Email</strong>
              <p>support@cartrescue.ai</p>
            </div>
          </div>
          <div className="support-contact-item">
            <span className="support-icon">📱</span>
            <div>
              <strong>Phone</strong>
              <p>+91 98765 43210</p>
            </div>
          </div>
          <div className="support-contact-item">
            <span className="support-icon">🕐</span>
            <div>
              <strong>Hours</strong>
              <p>Mon-Fri, 9am-6pm IST</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
