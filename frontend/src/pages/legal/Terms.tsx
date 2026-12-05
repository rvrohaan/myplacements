import { ContactBlock, LegalPage, OPERATOR } from './legal'

export default function Terms() {
  return (
    <LegalPage title="Terms & Conditions">
      <p>
        These Terms govern your use of myjobcoach.in and the portals under it (the
        &ldquo;Service&rdquo;), operated by {OPERATOR.name} (&ldquo;we&rdquo;, &ldquo;us&rdquo;). By
        creating an account, signing in or using the Service you agree to these Terms.
      </p>

      <h2>The Service</h2>
      <p>
        MyJobCoach helps students prepare for placements and helps colleges and employers run
        campus hiring. Depending on who you are, it provides AI practice tools (mock interviews,
        group discussions, resume review, skill-gap reports and study plans), job and internship
        discovery, a placement passport, placement-cell management for colleges, and skill-based
        candidate search for employers. Some features are limited by monthly allowances and some
        require a paid plan.
      </p>

      <h2>Accounts</h2>
      <p>
        You may reach the Service either by signing up yourself or through a college that uses
        MyJobCoach, in which case your college administers your account. You are responsible for
        keeping your password confidential and for activity under your account, and you agree to
        give accurate information. Accounts are for one person; do not share them.
      </p>

      <h2>Plans, allowances and payments</h2>
      <p>
        Paid plans are bought for a fixed prepaid period — one month or one year — through our
        third-party payment gateway, and they expire at the end of that period rather than renewing
        automatically. Prices and the allowances each plan includes are shown at the point of
        purchase. Allowances reset each month and unused allowance does not carry over. We may
        change prices and allowances for future purchases; a period you have already paid for is
        not affected. Colleges are billed separately by agreement rather than through online
        checkout. Payments are covered by our{' '}
        <a href="/refund">Refund &amp; Cancellation Policy</a>.
      </p>

      <h2>AI features</h2>
      <p>
        Feedback, scores, plans and suggestions produced by the Service are generated automatically
        and are intended as practice and guidance. They are not professional career advice, not an
        assessment recognised by any employer or institution, and <strong>not a guarantee of an
        interview, an offer or a placement</strong>. Check anything important before you rely on
        it. Readiness scores reflect only what you have actually been assessed on through the
        Service.
      </p>

      <h2>Your content</h2>
      <p>
        Content you upload or create — your resume, answers, projects and achievements — remains
        yours. You grant us permission to store and process it to operate the Service, including
        sending it to the AI providers that power the features you use. The Service itself and
        everything in it other than your content remains ours.
      </p>

      <h2>Being found by employers</h2>
      <p>
        Students are not visible to employers by default. Your profile can be searched by approved
        employers only if you opt in, and where your college is involved, only if your college also
        permits it. You can opt out at any time, after which employers lose access. See the{' '}
        <a href="/privacy">Privacy Policy</a>.
      </p>

      <h2>Acceptable use</h2>
      <ul>
        <li>Do not misuse the Service, disrupt it, or try to reach data that is not yours.</li>
        <li>Do not upload unlawful content, or content about another person without their consent.</li>
        <li>Do not misrepresent your qualifications, achievements or identity.</li>
        <li>Do not scrape, resell or republish student profiles or other content from the Service.</li>
        <li>Employers may use candidate information only to consider candidates for their own roles.</li>
      </ul>

      <h2>Suspension and termination</h2>
      <p>
        You may stop using the Service at any time and ask us to delete your account. We may suspend
        or close an account that breaches these Terms, or where a college or employer account is
        closed. Closure does not entitle you to a refund except as our Refund &amp; Cancellation
        Policy states.
      </p>

      <h2>Disclaimer</h2>
      <p>
        The Service is provided &ldquo;as is&rdquo; without warranties of any kind. We do not
        guarantee uninterrupted or error-free operation, and we do not guarantee any employment
        outcome.
      </p>

      <h2>Limitation of liability</h2>
      <p>
        To the maximum extent permitted by law, we are not liable for indirect or consequential
        damages arising from use of the Service. Where liability cannot be excluded, it is limited
        to the amount you paid us in the twelve months before the claim.
      </p>

      <h2>Changes</h2>
      <p>
        We may update these Terms and will change the effective date above. Continuing to use the
        Service after a change means you accept the updated Terms.
      </p>

      <h2>Governing law</h2>
      <p>These Terms are governed by the laws of India.</p>

      <ContactBlock />
    </LegalPage>
  )
}
