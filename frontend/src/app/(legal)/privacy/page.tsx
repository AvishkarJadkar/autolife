import type { Metadata } from "next";
import Link from "next/link";
import { CONTACT_EMAIL, LegalSection, LegalTitle } from "@/components/common/legal";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description: "What Autolife collects, why, who it is shared with, and how to delete it.",
};

const mail = <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>;

export default function PrivacyPage() {
  return (
    <article>
      <LegalTitle
        title="Privacy Policy"
        intro={
          <p>
            Autolife (autolifeos.in) is a personal organiser: tasks, reminders, calendar, journal, goals, notes about
            what matters to you, and an AI assistant that works with them. It is run by an independent developer in
            India. This page explains, in plain words, what the service stores, why, who else sees it, and how you
            control it. Questions: {mail}.
          </p>
        }
      />

      <LegalSection title="What we collect">
        <ul>
          <li>
            <strong>Your account:</strong> name, email address, a hashed password (we never store the password itself),
            timezone and the preferences you choose.
          </li>
          <li>
            <strong>What you put in:</strong> tasks, reminders, calendar events, journal entries, goals and habits,
            memories you ask the assistant to keep, and your conversations with the assistant.
          </li>
          <li>
            <strong>Google Calendar, only if you connect it:</strong> see{" "}
            <a href="#google">Google user data</a> below.
          </li>
          <li>
            <strong>Your own AI key, only if you add one:</strong> stored encrypted, used only to make AI requests you
            ask for.
          </li>
          <li>
            <strong>Security records:</strong> your sign-in sessions (with the device&apos;s IP address and browser),
            and an activity log of changes made in your account, so you can review them in Settings.
          </li>
        </ul>
        <p>
          The site uses two cookies: one that keeps you signed in and one that protects forms against forgery. There
          is no advertising, no analytics and no third-party tracking.
        </p>
      </LegalSection>

      <LegalSection title="How we use it">
        <p>
          Only to provide the features you use: showing and organising your information, delivering your reminders and
          notifications, running the automations you turn on, and answering your requests to the assistant. We do not
          sell your data, use it for advertising, or build profiles for anyone else.
        </p>
      </LegalSection>

      <LegalSection id="google" title="Google user data">
        <p>
          If you choose to connect Google Calendar, Autolife asks Google for permission to view and edit events in your
          primary calendar, plus your Google account&apos;s email address to show which account is connected. Google
          shows you exactly what is being requested before you agree.
        </p>
        <ul>
          <li>
            <strong>How it is used:</strong> your events appear in Autolife&apos;s calendar, plans and reminders work
            around them, and changes you make in Autolife are saved back to Google Calendar. The assistant can read your
            events to answer your requests, and never changes an existing event without your approval.
          </li>
          <li>
            <strong>How it is stored:</strong> a copy of your events is kept so the calendar works quickly. Google&apos;s
            access tokens are encrypted and stay on our server; they are never sent to your browser or to an AI model.
          </li>
          <li>
            <strong>Sharing:</strong> calendar data is not sold, not used for advertising, and not shared with anyone,
            except that the details needed to answer an assistant request are sent to the AI provider that handles it
            (see below). It is never used to train AI models. No person reads it unless you ask us to for support,
            or the law or the security of the service requires it.
          </li>
          <li>
            <strong>Removing it:</strong> disconnect in Settings → Connections at any time. Autolife then revokes its
            access at Google and deletes the synced copies of your events. Your events in Google Calendar itself are not
            touched. You can also remove access from your Google Account&apos;s security settings.
          </li>
        </ul>
        <p>
          Autolife&apos;s use and transfer to any other app of information received from Google APIs will adhere to the{" "}
          <a href="https://developers.google.com/terms/api-services-user-data-policy" rel="noopener noreferrer">
            Google API Services User Data Policy
          </a>
          , including the Limited Use requirements.
        </p>
      </LegalSection>

      <LegalSection title="Who else processes your data">
        <ul>
          <li>
            <strong>Cloudflare</strong> carries traffic between your browser and our server and provides HTTPS. It does
            not store the content of your account.
          </li>
          <li>
            <strong>An AI provider, when you use AI features:</strong> the text a request needs (your message and the
            relevant tasks, events, memories or notes) is sent to the AI model that answers it. That is either the
            provider configured for the service or the one whose key you added yourself. Without AI features, nothing is
            sent. Settings → AI model shows which provider is used.
          </li>
          <li>
            <strong>Google</strong>, only if you connect Google Calendar, as described above.
          </li>
          <li>
            <strong>An email delivery service</strong>, if email notifications are switched on, to send messages to
            your address.
          </li>
        </ul>
        <p>We may disclose information if the law requires it, and will tell you when we are allowed to.</p>
      </LegalSection>

      <LegalSection title="Where it is stored and how it is protected">
        <p>
          Your data is stored in a database on a server we operate. Connections use HTTPS, passwords are hashed,
          connected-account tokens and AI keys are encrypted, and the database keeps each person&apos;s records
          separate so one account cannot read another&apos;s. No system is perfectly secure; if a breach affects your
          data we will tell you without undue delay.
        </p>
      </LegalSection>

      <LegalSection title="How long we keep it">
        <ul>
          <li>Your content stays until you delete it or delete your account.</li>
          <li>
            Assistant conversations are deleted automatically after 90 days without use by default; you can change this
            in Settings.
          </li>
          <li>Deleting your account removes everything linked to it, including connected Google data.</li>
        </ul>
      </LegalSection>

      <LegalSection title="Your choices and rights">
        <ul>
          <li>See, edit and delete your information in the app at any time.</li>
          <li>Download a copy of your data from Settings → Account.</li>
          <li>Review and delete what the assistant remembers in Memory.</li>
          <li>Disconnect Google, or delete your account, from Settings.</li>
        </ul>
        <p>
          For anything you can&apos;t do in the app, including questions or complaints about how your data is handled,
          write to {mail}. We aim to reply within 30 days.
        </p>
      </LegalSection>

      <LegalSection title="Children">
        <p>
          Autolife is meant for people aged 18 or older. If you are under 18, use it only with a parent&apos;s or
          guardian&apos;s permission. If you believe a child has given us data without that permission, contact us and
          we will delete it.
        </p>
      </LegalSection>

      <LegalSection title="Changes">
        <p>
          If this policy changes, the date at the top changes too. For significant changes we will let you know in the
          app before they take effect. The <Link href="/terms">Terms of Service</Link> cover using the service.
        </p>
      </LegalSection>
    </article>
  );
}
