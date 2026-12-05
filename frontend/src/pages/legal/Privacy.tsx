import { ContactBlock, LegalPage, OPERATOR } from './legal'

export default function Privacy() {
  return (
    <LegalPage title="Privacy Policy">
      <p>
        MyJobCoach (&ldquo;we&rdquo;, &ldquo;us&rdquo;), operated by {OPERATOR.name}, is committed
        to protecting the privacy of everyone who uses myjobcoach.in and the portals under it (the
        &ldquo;Service&rdquo;). This policy explains what we collect and what we do with it.
      </p>

      <h2>Information we collect</h2>
      <ul>
        <li>
          <strong>Account information</strong> you or your college provide: name, email address,
          and for a college student, roll number, branch, graduation year and similar academic
          details.
        </li>
        <li>
          <strong>Content you add</strong>: your resume, projects, internships, certifications,
          achievements, practice answers and applications.
        </li>
        <li>
          <strong>Usage data</strong>: which features you use and when, including how much of your
          monthly AI allowance you have used.
        </li>
        <li>
          <strong>Payment information</strong> processed by our third-party payment gateway. We do
          not store full card or banking details ourselves; the gateway handles them and tells us
          only whether a payment succeeded.
        </li>
      </ul>

      <h2>How we use information</h2>
      <p>
        To provide and improve the Service, generate the AI feedback and reports you ask for, meter
        plan allowances and process payments, show your college the placement information it needs
        to run its placement cell, respond to support requests, and meet legal obligations.
      </p>

      <h2>AI processing</h2>
      <p>
        Features such as mock interviews, resume review, skill-gap reports and study plans work by
        sending the relevant part of your content to a third-party AI provider to generate a
        response. We send only what the feature needs. Do not paste anything into the Service that
        you would not want processed this way.
      </p>

      <h2>What your college can see</h2>
      <p>
        If you reach MyJobCoach through a college, your college&rsquo;s placement staff can see your
        academic record, your drive applications and outcomes, and your readiness information, so
        they can run placements and support you. Each college is kept separate from every other
        college on the platform. Students who sign up on their own are not attached to any college.
      </p>

      <h2>What employers can see</h2>
      <p>
        Employers cannot see your profile unless you opt in to being found, and, where a college
        administers your account, unless your college also permits it. Before an employer opens
        your profile they see only branch, graduation year, college and skills. Opening a profile
        reveals your name, email, resume and placement passport. You can opt out at any time and
        employers lose access.
      </p>

      <h2>Sharing</h2>
      <p>
        We do not sell personal data. We share information only with the service providers who help
        us operate — our AI provider, payment gateway, email provider and hosting provider — with
        your college and with employers as described above, and where required by law.
      </p>

      <h2>Retention</h2>
      <p>
        We keep your information while your account exists and for as long as we need it to meet
        legal and accounting obligations. A college may retain placement records for its own
        reporting after you leave.
      </p>

      <h2>Data security</h2>
      <p>
        We take reasonable technical and organisational measures to protect your information. No
        method of transmission over the internet is fully secure.
      </p>

      <h2>Your choices</h2>
      <p>
        You can edit most of your information in your account, and turn employer visibility on or
        off at any time. To request access to or deletion of your account data, email us at{' '}
        <a href={`mailto:${OPERATOR.email}`}>{OPERATOR.email}</a>. If your college administers your
        account, some records are its to decide on and we will point you to it.
      </p>

      <h2>Children</h2>
      <p>
        The Service is intended for students in higher education and is not directed at children
        under 13.
      </p>

      <h2>Changes</h2>
      <p>We may update this policy and will change the effective date above.</p>

      <ContactBlock />
    </LegalPage>
  )
}
