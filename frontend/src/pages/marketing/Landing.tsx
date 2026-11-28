import { useEffect, useState } from 'react'
import {
  BarChart3,
  Building2,
  ChevronDown,
  LogIn,
  Bot,
  GraduationCap,
  Briefcase,
  Home,
  IndianRupee,
  LayoutGrid,
  LineChart,
  ListChecks,
  MessagesSquare,
  Rocket,
  Search,
  Sparkles,
} from 'lucide-react'
import Hero from '@/components/ui/animated-shader-hero'
import { GlassmorphismNavBar } from '@/components/ui/glassmorphism-navbar'
import { BentoFeatures, type BentoFeature } from '@/components/ui/bento-features'
import { HowItWorks, type HowItWorksStep } from '@/components/ui/how-it-works'
import PricingTable, { type Plan, type PlanGroup } from '@/components/ui/modern-pricing-table'
import FindPortalModal from '@/pages/marketing/FindPortalModal'
import { PortalSpotlight, RecruiterPreview, StudentPreview, UniversityPreview } from '@/pages/marketing/PortalSpotlight'
import { recruiterPortalUrl, studentPortalUrl } from '@/lib/tenant'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

// Public marketing home page, served on the apex domain (myjobcoach.in).
// Colleges live on their own subdomains; this page just sells the product.

// Bento rhythm: wide, square / square, wide.
const FEATURES: BentoFeature[] = [
  {
    icon: Bot,
    title: 'AI Auto-Allocation',
    text: 'AI matches every company to the right placement officer — region, sector, relationship history, workload and priority all considered. You preview, review, then apply.',
    wide: true,
  },
  {
    icon: GraduationCap,
    title: 'Student Portal',
    text: 'AI mock interviews, resume reviews, skill reports and drive applications — one login for every student.',
  },
  {
    icon: MessagesSquare,
    title: 'Communication Tracking',
    text: 'Every recruiter call, mail and visit logged against the company, with follow-ups that never slip.',
  },
  {
    icon: LineChart,
    title: 'Placement Analytics',
    text: 'Live dashboards for drives, offers and branch-wise outcomes — with reports ready for NAAC and NIRF submissions the day they are due.',
    wide: true,
  },
]

const STEPS: HowItWorksStep[] = [
  {
    icon: <Rocket className="h-6 w-6" strokeWidth={1.5} />,
    title: 'Onboard your college',
    description: 'Get your own portal on a dedicated subdomain and bring your data over in minutes.',
    benefits: [
      'yourcollege.myjobcoach.in from day one',
      'Excel import for students and companies',
      'Role-based access for the whole placement team',
    ],
  },
  {
    icon: <Bot className="h-6 w-6" strokeWidth={1.5} />,
    title: 'Run drives with AI',
    description: 'Let AI allocate officers to companies and keep every drive and follow-up on track.',
    benefits: [
      'AI officer-to-company allocation',
      'Drive rounds and offer tracking',
      'Communication log with follow-up alerts',
    ],
  },
  {
    icon: <BarChart3 className="h-6 w-6" strokeWidth={1.5} />,
    title: 'Place students and prove it',
    description: 'Students prepare in their own portal while you watch outcomes move in real time.',
    benefits: [
      'AI mock interviews and resume review',
      'Live branch-wise analytics',
      'NAAC/NIRF-ready reports',
    ],
  },
]

// Set to false to hide the pricing section (and its nav item) again.
const SHOW_PRICING = true

// College pricing, confirmed 2026-11-14. Nothing charges these (colleges are
// billed by agreement, not online checkout).
const COLLEGE_PLANS: Plan[] = [
  {
    title: 'Starter',
    price: { monthly: 4999, yearly: 47990 },
    description: 'For smaller colleges getting their placement cell organised',
    features: [
      'Up to 1,000 students',
      'Company database & drive management',
      'Student portal with AI practice',
      'Excel import for students & companies',
      'Email support',
    ],
    ctaText: 'Book a Demo',
    ctaHref: 'mailto:hello@myjobcoach.in?subject=MyJobCoach%20Demo%20-%20Starter',
  },
  {
    title: 'Professional',
    price: { monthly: 9999, yearly: 95990 },
    description: 'For established placement cells that want AI doing the legwork',
    features: [
      'Up to 5,000 students',
      'Everything in Starter',
      'AI officer auto-allocation',
      'Communication tracking & follow-up alerts',
      'Training monitoring',
      'Analytics with NAAC/NIRF-ready reports',
      'Priority support',
    ],
    ctaText: 'Book a Demo',
    ctaHref: 'mailto:hello@myjobcoach.in?subject=MyJobCoach%20Demo%20-%20Professional',
    isFeatured: true,
  },
  {
    title: 'Enterprise',
    price: { monthly: 19999, yearly: 191990 },
    description: 'For universities and college groups running multiple campuses',
    features: [
      'Unlimited students',
      'Everything in Professional',
      'Multi-college console',
      'Custom onboarding & data migration',
      'Dedicated success manager',
    ],
    ctaText: 'Contact Sales',
    ctaHref: 'mailto:hello@myjobcoach.in?subject=MyJobCoach%20Enterprise',
  },
]

// Student plans. Prices and allowances MUST match backend
// app/services/entitlements.py (PRICES_INR, FEATURES, ALWAYS_FREE) — checkout
// charges the backend's figures, not these.
const STUDENT_PLANS: Plan[] = [
  {
    title: 'Free',
    price: { monthly: 0, yearly: 0 },
    description: 'Everything you need to start preparing',
    features: [
      'Job & internship discovery',
      'Placement passport',
      'Mock exams from the question bank',
      'Drive prep kits',
      '1 mock interview set & 8 AI answer reviews a month',
      '1 AI resume review a month',
      '5 company profiles a month, with careers pages & openings',
      'Resume builder with PDF download',
    ],
    ctaText: 'Sign up free',
    ctaHref: studentPortalUrl('/signup'),
  },
  {
    title: 'Premium',
    price: { monthly: 149, yearly: 999 },
    description: 'More AI practice for serious preparation',
    features: [
      'Everything in Free',
      '3 mock interview sets & 30 AI answer reviews a month',
      '4 evaluated group discussions a month',
      '4 AI study plans a month',
      '5 AI resume reviews & 5 skill-gap reports a month',
      '50 company profiles a month',
      '5 AI role-specific resumes a month',
      '5 AI industry project idea sets & 3 research idea sets a month',
    ],
    ctaText: 'Get Premium',
    ctaHref: studentPortalUrl('/signup'),
    isFeatured: true,
  },
  {
    title: 'Gold',
    price: { monthly: 299, yearly: 1999 },
    description: 'The most practice, for placement season',
    features: [
      'Everything in Premium',
      '10 mock interview sets & 100 AI answer reviews a month',
      '10 evaluated group discussions a month',
      '10 AI study plans & 10 career recommendations a month',
      '20 AI resume reviews & 20 skill-gap reports a month',
      '200 company profiles a month',
      '20 AI role-specific resumes a month',
      '20 AI industry project idea sets & 10 research idea sets a month',
    ],
    ctaText: 'Get Gold',
    ctaHref: studentPortalUrl('/signup'),
  },
]

// Recruiter (company) plans. MUST match backend app/services/talent.py
// (PRICES_INR, PROFILE_VIEWS). Confirmed 2026-11-14.
const RECRUITER_PLANS: Plan[] = [
  {
    title: 'Free',
    price: { monthly: 0, yearly: 0 },
    description: 'Try skill-based hiring at no cost',
    features: [
      'Search opted-in students by skill',
      'Open 10 new profiles a month',
      'Shortlist candidates',
      'Whole team on one company account',
      'Opened profiles stay open for your company',
    ],
    ctaText: 'Create an account',
    ctaHref: recruiterPortalUrl('/signup'),
  },
  {
    title: 'Premium',
    price: { monthly: 2999, yearly: 29999 },
    description: 'For companies hiring every season',
    features: [
      'Everything in Free',
      'Open 100 new profiles a month',
    ],
    ctaText: 'Get Premium',
    ctaHref: recruiterPortalUrl('/signup'),
    isFeatured: true,
  },
  {
    title: 'Gold',
    price: { monthly: 7999, yearly: 79999 },
    description: 'For high-volume campus hiring',
    features: [
      'Everything in Premium',
      'Open 400 new profiles a month',
    ],
    ctaText: 'Get Gold',
    ctaHref: recruiterPortalUrl('/signup'),
  },
]

const PRICING_GROUPS: PlanGroup[] = [
  {
    key: 'colleges',
    label: 'Colleges',
    note: 'One subscription per college — every officer, student and drive included.',
    plans: COLLEGE_PLANS,
  },
  {
    key: 'students',
    label: 'Students',
    note: 'For students signing up on their own. Allowances reset every month.',
    plans: STUDENT_PLANS,
  },
  {
    key: 'recruiters',
    label: 'Recruiters',
    note: 'Per company, metered by new student profiles opened each month.',
    plans: RECRUITER_PLANS,
  },
]

const UNIVERSITY_POINTS = [
  {
    title: 'Companies, drives and students in one place',
    text: 'Track every recruiter, HR contact, drive and round result, with each student’s eligibility worked out for you.',
  },
  {
    title: 'AI officer allocation',
    text: 'AI suggests which placement officer should own which company, by region, sector, relationship and workload.',
  },
  {
    title: 'Readiness analytics',
    text: 'See which students are ready for which roles, branch by branch, and who needs training before the next drive.',
  },
  {
    title: 'Verified student records',
    text: 'Departments verify projects, internships and certifications, so recruiters see skills your college has checked.',
  },
  {
    title: 'Curriculum and roadmaps',
    text: 'Add your curriculum and every student gets a semester-by-semester roadmap built on your actual courses.',
  },
  {
    title: 'Reports for leadership',
    text: 'Daily officer updates, a digest for the head of placements and placement reports ready to share.',
  },
]

const STUDENT_POINTS = [
  {
    title: 'Role readiness score',
    text: 'See how ready you are for your target role across technical, aptitude, communication, resume, projects and interview skills.',
  },
  {
    title: '30-day plan & daily coach',
    text: 'A personal prep plan with one clear task for today, built around your weakest areas.',
  },
  {
    title: 'AI mock interviews & GD',
    text: 'HR, technical and behavioural rounds — answer out loud and get feedback on content and delivery. Practise group discussions too.',
  },
  {
    title: 'Resume review & skill gaps',
    text: 'AI feedback on your resume and a report on the skills your target companies expect.',
  },
  {
    title: 'Placement passport',
    text: 'A shareable profile where every skill and achievement is labelled verified, college-confirmed or self-reported.',
  },
  {
    title: 'Get found by recruiters',
    text: 'Opt in and verified companies can discover you by your skills. Opt out any time and access is revoked.',
  },
]

const RECRUITER_POINTS = [
  {
    title: 'Search by skill',
    text: 'Find students across colleges by the skills you need — not by which campus you happened to visit.',
  },
  {
    title: 'Know what is proven',
    text: 'Every skill shows whether it was verified, confirmed by the college or self-reported.',
  },
  {
    title: 'Only willing candidates',
    text: 'Every student in the pool chose to be found, and their college allowed it.',
  },
  {
    title: 'Open, shortlist, reach out',
    text: 'Search cards show the college, branch, graduation year and skills; open a profile to see name, email, resume and placement passport.',
  },
  {
    title: 'Verified companies only',
    text: 'Sign up with your work email. We approve each company before it can search.',
  },
  {
    title: 'Start free',
    text: 'Open 10 new profiles a month for free; upgrade your company plan when you need more.',
  },
]

// Section id -> nav item name, in page order.
const SECTION_NAV: Array<[string, string]> = [
  ['hero', 'Home'],
  ['features', 'Features'],
  ['for-universities', 'For Universities'],
  ['for-students', 'For Students'],
  ['for-recruiters', 'For Recruiters'],
  ['how-it-works', 'How It Works'],
  ...(SHOW_PRICING ? ([['pricing', 'Pricing']] as Array<[string, string]>) : []),
]

export default function Landing() {
  const [activeSection, setActiveSection] = useState('Home')
  const [finderOpen, setFinderOpen] = useState(false)

  const scrollTo = (id: string) => () =>
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })

  // Scroll-spy: the section crossing a thin band around the viewport middle
  // owns the navbar highlight, so exactly one item is active at a time.
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue
          const match = SECTION_NAV.find(([id]) => id === entry.target.id)
          if (match) setActiveSection(match[1])
        }
      },
      { rootMargin: '-45% 0px -50% 0px', threshold: 0 },
    )
    for (const [id] of SECTION_NAV) {
      const el = document.getElementById(id)
      if (el) observer.observe(el)
    }
    return () => observer.disconnect()
  }, [])

  return (
    <div className="bg-black">
      {/* Brand wordmark, clear of the centered nav pill. */}
      <a
        href="/"
        className="fixed top-6 left-6 z-50 hidden sm:flex items-center gap-2 text-white font-semibold tracking-tight"
      >
        <span className="h-2.5 w-2.5 rounded-full bg-gradient-to-r from-blue-400 to-cyan-400" />
        MyJobCoach
      </a>

      {/* Sign in, top-right. One menu rather than separate buttons: the
          centred nav pill leaves only ~200px of room beside it on a laptop. */}
      <div className="fixed top-6 right-4 sm:right-6 z-50">
        <DropdownMenu modal={false}>
          <DropdownMenuTrigger
            className="flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-4 py-2 text-sm font-semibold text-white shadow-lg outline-none transition-colors hover:bg-white/20 focus-visible:ring-2 focus-visible:ring-sky-400"
            style={{ backdropFilter: 'blur(20px) saturate(180%)', WebkitBackdropFilter: 'blur(20px) saturate(180%)' }}
          >
            <LogIn className="h-4 w-4" aria-hidden />
            Sign in
            <ChevronDown className="h-3.5 w-3.5 opacity-70" aria-hidden />
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align="end"
            sideOffset={8}
            className="w-60 rounded-xl border-white/15 bg-slate-900/95 p-1.5 text-white shadow-xl"
          >
            <DropdownMenuItem asChild className="cursor-pointer rounded-lg px-3 py-2.5 focus:bg-white/10 focus:text-white">
              <a href={studentPortalUrl('/login')} className="flex items-start gap-3">
                <GraduationCap className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden />
                <span>
                  <span className="block text-sm font-medium">Student sign in</span>
                  <span className="block text-xs text-gray-400">Signed up on your own</span>
                </span>
              </a>
            </DropdownMenuItem>
            <DropdownMenuItem asChild className="cursor-pointer rounded-lg px-3 py-2.5 focus:bg-white/10 focus:text-white">
              <a href={recruiterPortalUrl('/login')} className="flex items-start gap-3">
                <Briefcase className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden />
                <span>
                  <span className="block text-sm font-medium">Recruiter sign in</span>
                  <span className="block text-xs text-gray-400">Hiring teams and HR</span>
                </span>
              </a>
            </DropdownMenuItem>
            <DropdownMenuItem
              onSelect={() => setFinderOpen(true)}
              className="cursor-pointer rounded-lg px-3 py-2.5 focus:bg-white/10 focus:text-white"
            >
              <span className="flex items-start gap-3">
                <Building2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden />
                <span>
                  <span className="block text-sm font-medium">College staff &amp; students</span>
                  <span className="block text-xs text-gray-400">Find your college's portal</span>
                </span>
              </span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <GlassmorphismNavBar
        active={activeSection}
        items={[
          {
            name: 'Home',
            icon: Home,
            action: () => window.scrollTo({ top: 0, behavior: 'smooth' }),
          },
          { name: 'Features', icon: LayoutGrid, action: scrollTo('features') },
          { name: 'For Universities', icon: Building2, action: scrollTo('for-universities') },
          { name: 'For Students', icon: GraduationCap, action: scrollTo('for-students') },
          { name: 'For Recruiters', icon: Briefcase, action: scrollTo('for-recruiters') },
          { name: 'How It Works', icon: ListChecks, action: scrollTo('how-it-works') },
          ...(SHOW_PRICING
            ? [{ name: 'Pricing', icon: IndianRupee, action: scrollTo('pricing') }]
            : []),
          { name: 'Find Portal', icon: Search, action: () => setFinderOpen(true) },
        ]}
      />

      <section id="hero">
      <Hero
        trustBadge={{
          icon: <Sparkles className="h-4 w-4" />,
          text: 'AI-powered placement management for colleges',
        }}
        headline={{ line1: 'Campus Placements,', line2: 'Reimagined with AI' }}
        subtitle="One platform for placement cells to manage companies, drives, students and training — with AI that allocates officers, reviews resumes and coaches students for interviews."
        buttons={{
          primary: { text: 'Find Your Portal', onClick: () => setFinderOpen(true) },
          secondary: { text: 'Students: start free', onClick: () => { window.location.href = studentPortalUrl('/signup') } },
        }}
      />
      </section>

      <BentoFeatures
        id="features"
        badge="Platform"
        heading="Everything your placement cell runs on"
        subheading="Built for placement officers, heads and students — each college on its own secure subdomain."
        features={FEATURES}
      />

      <PortalSpotlight
        id="for-universities"
        badge="For Universities"
        icon={Building2}
        heading="Run your whole placement season from one place"
        subheading="For placement cells, deans and leadership. Each university gets its own secure portal on a MyJobCoach subdomain, with its staff, students and data kept apart from every other college."
        points={UNIVERSITY_POINTS}
        primary={{ text: 'Book a demo', href: 'mailto:hello@myjobcoach.in?subject=MyJobCoach%20Demo%20-%20University' }}
        secondary={SHOW_PRICING ? { text: 'See plans for colleges', href: '#pricing' } : undefined}
        note="Already on MyJobCoach? Use Find Portal to reach your university’s site."
        preview={<UniversityPreview />}
        reverse
        className="bg-gray-950"
      />

      <PortalSpotlight
        id="for-students"
        badge="Student Portal"
        icon={GraduationCap}
        heading="Your personal placement coach"
        subheading="Learn, prepare and get placed. Use it through your college's MyJobCoach portal — or, if your college isn't on MyJobCoach yet, sign up on your own for free."
        points={STUDENT_POINTS}
        primary={{ text: 'Sign up free', href: studentPortalUrl('/signup') }}
        secondary={{ text: 'Student sign in', href: studentPortalUrl('/login') }}
        note="Already have a login from your college? Use Find Portal to reach your college's site."
        preview={<StudentPreview />}
        className="bg-black"
      />

      <PortalSpotlight
        id="for-recruiters"
        badge="Recruiter Portal"
        icon={Briefcase}
        heading="Hire students by what they can do"
        subheading="Search opted-in students from colleges across the country by skill, see which skills are proven, and shortlist the right candidates — no campus visit needed."
        points={RECRUITER_POINTS}
        primary={{ text: 'Create a recruiter account', href: recruiterPortalUrl('/signup') }}
        secondary={{ text: 'Recruiter sign in', href: recruiterPortalUrl('/login') }}
        note="Work email required. Accounts are approved before search is unlocked."
        preview={<RecruiterPreview />}
        reverse
        className="bg-gray-950"
      />

      <HowItWorks
        id="how-it-works"
        className="bg-black"
        heading="Up and running in three steps"
        subheading="From onboarding to placement reports — the whole cycle lives in one place."
        steps={STEPS}
      />

      {SHOW_PRICING && (
        <PricingTable
          id="pricing"
          heading="Simple, transparent pricing"
          subheading="Plans for placement cells, for students preparing on their own, and for companies hiring by skill."
          groups={PRICING_GROUPS}
        />
      )}

      <footer className="border-t border-white/10 bg-gray-950 py-10">
        <div className="max-w-6xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-sm text-gray-500">
          <span>© {new Date().getFullYear()} MyJobCoach. All rights reserved.</span>
          <div className="flex items-center gap-5">
            <a href={studentPortalUrl('/signup')} className="text-blue-400 hover:text-blue-300">
              Students: sign up free →
            </a>
            <a href={recruiterPortalUrl('/signup')} className="text-blue-400 hover:text-blue-300">
              Recruiters: hire here →
            </a>
            <button onClick={() => setFinderOpen(true)} className="text-blue-400 hover:text-blue-300">
              Find your college portal →
            </button>
          </div>
        </div>
      </footer>

      {finderOpen && <FindPortalModal onClose={() => setFinderOpen(false)} />}
    </div>
  )
}
