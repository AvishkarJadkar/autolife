import type { Metadata } from "next";
import Link from "next/link";
import { CONTACT_EMAIL, LegalSection, LegalTitle } from "@/components/common/legal";

export const metadata: Metadata = {
  title: "Terms of Service",
  description: "The rules for using Autolife.",
};

const mail = <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>;

export default function TermsPage() {
  return (
    <article>
      <LegalTitle
        title="Terms of Service"
        intro={
          <p>
            These terms apply when you use Autolife at autolifeos.in, a service run by an independent developer in
            India. By creating an account you agree to them. How your data is handled is explained in the{" "}
            <Link href="/privacy" className="underline underline-offset-2">
              Privacy Policy
            </Link>
            .
          </p>
        }
      />

      <LegalSection title="Your account">
        <ul>
          <li>Give accurate details, keep your password to yourself, and tell us if you think your account is misused.</li>
          <li>You must be 18 or older, or use Autolife with a parent&apos;s or guardian&apos;s permission.</li>
          <li>You are responsible for what happens in your account.</li>
        </ul>
      </LegalSection>

      <LegalSection title="Your content">
        <p>
          What you put into Autolife stays yours. You allow us to store and process it only to run the service for you,
          as described in the Privacy Policy. You can export or delete it at any time.
        </p>
      </LegalSection>

      <LegalSection title="The AI assistant">
        <p>
          The assistant can be wrong. Check its suggestions, plans and drafts before relying on them, especially for
          anything important to your health, money, work or legal matters. Actions that reach outside Autolife or are
          hard to undo wait for your approval, and you stay responsible for what you approve.
        </p>
      </LegalSection>

      <LegalSection title="Connected services">
        <p>
          If you connect another service, such as Google Calendar, its own terms also apply to your use of it. You can
          disconnect at any time in Settings.
        </p>
      </LegalSection>

      <LegalSection title="Acceptable use">
        <p>Don&apos;t use Autolife to:</p>
        <ul>
          <li>break the law or infringe anyone&apos;s rights;</li>
          <li>send spam or harass anyone;</li>
          <li>try to get into other people&apos;s accounts or data, or test the service&apos;s security without our permission;</li>
          <li>overload, disrupt or reverse-engineer the service, or access it by automated means at a scale a person wouldn&apos;t.</li>
        </ul>
        <p>We may suspend or close accounts that do, and will explain why unless the law prevents it.</p>
      </LegalSection>

      <LegalSection title="Availability and changes">
        <p>
          Autolife is an early-stage service run by one person. It is provided as it is, and may be unavailable at times,
          change, or stop. If we ever shut it down, we will give you notice and time to export your data. Keep your own
          copy of anything you can&apos;t afford to lose.
        </p>
      </LegalSection>

      <LegalSection title="Responsibility">
        <p>
          As far as the law allows, we are not liable for indirect losses, or for losses caused by relying on the
          assistant&apos;s output, missed reminders, or the service being unavailable. Nothing in these terms limits
          rights you have under the law that cannot be limited.
        </p>
      </LegalSection>

      <LegalSection title="Ending">
        <p>
          You can delete your account at any time in Settings → Account. These terms are governed by the laws of India.
        </p>
      </LegalSection>

      <LegalSection title="Changes and contact">
        <p>
          If these terms change, the date at the top changes too, and we will tell you in the app about significant
          changes before they take effect. Questions: {mail}.
        </p>
      </LegalSection>
    </article>
  );
}
