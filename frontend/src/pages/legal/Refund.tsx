import { ContactBlock, LegalPage, OPERATOR } from './legal'

export default function Refund() {
  return (
    <LegalPage title="Refund & Cancellation Policy">
      <p>
        This policy explains how payments for MyJobCoach plans on myjobcoach.in, operated by{' '}
        {OPERATOR.name}, are handled.
      </p>

      <h2>Refunds</h2>
      <p>
        <strong>All purchases are final.</strong> We do not refund a paid plan once the purchase is
        complete, whether or not the plan&rsquo;s AI allowances have been used. Please use the free
        plan first to decide whether MyJobCoach suits you — it stays free and does not expire.
      </p>

      <h2>Cancellation</h2>
      <p>
        There is no recurring subscription to cancel. A plan is bought for a fixed prepaid period —
        one month or one year — and simply expires at the end of it. Nothing is charged again unless
        you buy another period yourself, so letting a plan lapse costs you nothing. You keep access
        to everything the plan includes until the period ends, and your account stays open on the
        free plan afterwards.
      </p>

      <h2>Payments that did not go through</h2>
      <p>
        If money left your account but your plan was not activated, that is a failed payment, not a
        refund request. Email us with your account email and the payment reference and we will
        reconcile it with the payment gateway. Amounts the gateway did not capture are returned by
        your bank on the gateway&rsquo;s usual timeline.
      </p>

      <h2>Duplicate payments</h2>
      <p>
        If you were charged twice for the same period, write to us with both payment references and
        we will return the duplicate.
      </p>

      <h2>Colleges</h2>
      <p>
        Colleges are billed by agreement rather than through online checkout. Refunds and
        cancellation for a college subscription follow that agreement, not this page.
      </p>

      <h2>Questions</h2>
      <p>
        For any question about a payment, email{' '}
        <a href={`mailto:${OPERATOR.email}`}>{OPERATOR.email}</a> with your account email and the
        payment reference.
      </p>

      <ContactBlock />
    </LegalPage>
  )
}
