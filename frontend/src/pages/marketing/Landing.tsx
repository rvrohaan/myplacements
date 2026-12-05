import { useEffect, useState } from 'react'
import {
  Briefcase,
  Building2,
  CalendarCheck,
  ChevronDown,
  Code2,
  FileText,
  GraduationCap,
  Home,
  IndianRupee,
  LayoutGrid,
  ListChecks,
  LogIn,
  Bot,
  MessagesSquare,
  Rocket,
  Sparkles,
  Target,
  Trophy,
  UserPlus,
} from 'lucide-react'
import Hero from '@/components/ui/animated-shader-hero'
import { GlassmorphismNavBar } from '@/components/ui/glassmorphism-navbar'
import { BentoFeatures, type BentoFeature } from '@/components/ui/bento-features'
import { HowItWorks, type HowItWorksStep } from '@/components/ui/how-it-works'
import PricingTable, { type Plan, type PlanGroup } from '@/components/ui/modern-pricing-table'
import FindPortalModal from '@/pages/marketing/FindPortalModal'
import {
  PortalSpotlight,
  JobsPreview,
  RecruiterPreview,
  StudentPreview,
  UniversityPreview,
} from '@/pages/marketing/PortalSpotlight'
import { recruiterPortalUrl, studentPortalUrl } from '@/lib/tenant'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

// Public marketing home page, served on the apex domain (myjobcoach.in).
// It sells the student product: a student can sign up on their own and use the
// AI tools without their college being on MyJobCoach. Colleges and recruiters
// get their own sections lower down, and colleges live on their own subdomains.

// Bento rhythm: wide + square, square + wide, wide + square — three full rows.
const FEATURES: BentoFeature[] = [
  {
    icon: Bot,
    title: 'AI mock interviews',
    text: 'HR, technical and behavioural rounds on demand, generated for your branch and the role you are chasing. Answer out loud and get marked on content and delivery — group discussions included.',
    wide: true,
  },
  {
    icon: FileText,
    title: 'Resume review & builder',
    text: 'AI reads your resume the way a recruiter would, says what is weak, then builds a role-specific version you can download as a PDF.',
  },
  {
    icon: Target,
    title: 'Skill-gap reports',
    text: 'Name a target role or company and see exactly which skills you are missing — and which one to learn first.',
  },
  {
    icon: CalendarCheck,
    title: '30-day plan and a daily coach',
    text: 'A prep plan built around your weakest areas, with one clear task for today. Tick it off and watch your readiness score move.',
    wide: true,
  },
  {
    icon: Briefcase,
    title: 'Openings, drives and competitions',
    text: 'Jobs and internships discovered from across the web, hackathons and contests worth entering, your college drives if it is on MyJobCoach — and an application tracker that tells you what to chase.',
    wide: true,
  },
  {
    icon: Code2,
    title: 'Coding practice',
    text: 'Solve and run problems in the browser with nothing to install, and a hint when you stall.',
  },
]

const STEPS: HowItWorksStep[] = [
  {
    icon: <Rocket className="h-6 w-6" strokeWidth={1.5} />,
    title: 'Sign up in two minutes',
    description: 'A free account of your own. Your college does not have to be on MyJobCoach.',
    benefits: [
      'Free to start, no invite needed',
      'Tell us your branch, year and target role',
      'Your role readiness score the same day',
    ],
  },
  {
    icon: <Bot className="h-6 w-6" strokeWidth={1.5} />,
    title: 'Practise with AI every day',
    description: 'One clear task a day, and the AI tools to finish it in an evening.',
    benefits: [
      'Mock interviews, GD and coding practice',
      'Resume review and skill-gap reports',
      'Prep kits for the companies you are applying to',
    ],
  },
  {
    icon: <Trophy className="h-6 w-6" strokeWidth={1.5} />,
    title: 'Apply, and get found',
    description: 'Openings matched to you, applications tracked, and recruiters searching by skill.',
    benefits: [
      'Jobs, internships and eligible drives in one feed',
      'Every application tracked in one place',
      'Opt in and companies can discover you',
    ],
  },
]

// Set to false to hide the pricing section (and its nav item) again.
const SHOW_PRICING = true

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
    ctaHref: 'mailto:help@myjobcoach.in?subject=MyJobCoach%20Demo%20-%20Starter',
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
    ctaHref: 'mailto:help@myjobcoach.in?subject=MyJobCoach%20Demo%20-%20Professional',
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
    ctaHref: 'mailto:help@myjobcoach.in?subject=MyJobCoach%20Enterprise',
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

// Students first: they are who this page is for.
const PRICING_GROUPS: PlanGroup[] = [
  {
    key: 'students',
    label: 'Students',
    note: 'Sign up on your own. The free plan never expires, and allowances reset every month.',
    plans: STUDENT_PLANS,
  },
  {
    key: 'colleges',
    label: 'Colleges',
    note: 'One subscription per college — every officer, student and drive included.',
    plans: COLLEGE_PLANS,
  },
  {
    key: 'recruiters',
    label: 'Recruiters',
    note: 'Per company, metered by new student profiles opened each month.',
    plans: RECRUITER_PLANS,
  },
]

const PRACTICE_POINTS = [
  {
    title: 'Mock interviews on demand',
    text: 'HR, technical and behavioural sets built for your branch and target role. Answer out loud and the AI scores content and delivery.',
  },
  {
    title: 'Answer-by-answer feedback',
    text: 'Give one answer and get it marked on structure, evidence and clarity — with a stronger version to learn from.',
  },
  {
    title: 'Group discussions, evaluated',
    text: 'Practise GD topics and get judged on what panels actually watch for.',
  },
  {
    title: 'Coding practice in the browser',
    text: 'Run and test your solution with nothing to install, and a hint when you are stuck.',
  },
  {
    title: 'Role readiness score',
    text: 'One score across technical, aptitude, communication, resume, projects and interview skill. What you have not been assessed on stays unassessed, never guessed.',
  },
  {
    title: 'Prep kits per company',
    text: 'Before a specific drive, see the rounds, the topics and the questions worth rehearsing.',
  },
]

const GET_HIRED_POINTS = [
  {
    title: 'Jobs and internships, found for you',
    text: 'Openings discovered from across the web and matched to your branch, year and target role.',
  },
  {
    title: 'Your college drives too',
    text: 'If your college is on MyJobCoach, every drive you are eligible for shows up here and you apply in a click.',
  },
  {
    title: 'Application tracker',
    text: 'Everything you applied to in one list — and a recovery plan when a rejection lands.',
  },
  {
    title: 'Placement passport',
    text: 'A shareable profile where every skill and achievement is labelled verified, college-confirmed or self-reported.',
  },
  {
    title: 'Get found by recruiters',
    text: 'Opt in and approved companies can discover you by your skills. Opt out any time and access is revoked.',
  },
  {
    title: 'Know the company first',
    text: 'Company profiles, careers pages and what is moving in your field, so you walk in knowing more than the job description.',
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
  ['ai-tools', 'AI Tools'],
  ['practice', 'Practice'],
  ['get-hired', 'Get Hired'],
  ['how-it-works', 'How It Works'],
  ...(SHOW_PRICING ? ([['pricing', 'Pricing']] as Array<[string, string]>) : []),
  ['for-colleges', 'Colleges'],
  ['for-recruiters', 'Recruiters'],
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
            <DropdownMenuItem
              onSelect={() => setFinderOpen(true)}
              className="cursor-pointer rounded-lg px-3 py-2.5 focus:bg-white/10 focus:text-white"
            >
              <span className="flex items-start gap-3">
                <Building2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden />
                <span>
                  <span className="block text-sm font-medium">College students &amp; staff</span>
                  <span className="block text-xs text-gray-400">Find your college's portal</span>
                </span>
              </span>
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
          { name: 'AI Tools', icon: LayoutGrid, action: scrollTo('ai-tools') },
          { name: 'Practice', icon: MessagesSquare, action: scrollTo('practice') },
          { name: 'Get Hired', icon: Briefcase, action: scrollTo('get-hired') },
          { name: 'How It Works', icon: ListChecks, action: scrollTo('how-it-works') },
          ...(SHOW_PRICING
            ? [{ name: 'Pricing', icon: IndianRupee, action: scrollTo('pricing') }]
            : []),
          { name: 'Colleges', icon: Building2, action: scrollTo('for-colleges') },
          { name: 'Recruiters', icon: GraduationCap, action: scrollTo('for-recruiters') },
          {
            name: 'Register now',
            icon: UserPlus,
            action: () => {
              window.location.href = studentPortalUrl('/signup')
            },
          },
        ]}
      />

      <section id="hero">
      <Hero
        trustBadge={{
          icon: <Sparkles className="h-4 w-4" />,
          text: 'Your free AI career coach — for students',
        }}
        headline={{ line1: 'Get Job-Ready,', line2: 'With AI In Your Corner' }}
        subtitle="Practise interviews with AI, fix your resume, close your skill gaps and find the openings worth applying to. Everything between your last class and your first offer letter, in one place."
        buttons={{
          primary: { text: 'Start free', onClick: () => { window.location.href = studentPortalUrl('/signup') } },
          secondary: { text: 'See the AI tools', onClick: () => document.getElementById('ai-tools')?.scrollIntoView({ behavior: 'smooth' }) },
        }}
      />
      </section>

      <BentoFeatures
        id="ai-tools"
        badge="AI Tools"
        heading="The AI toolkit between you and your offer letter"
        subheading="Practice, feedback and openings in one place. Free to start, and nothing here needs your college's permission."
        features={FEATURES}
      />

      <PortalSpotlight
        id="practice"
        badge="AI Practice"
        icon={MessagesSquare}
        heading="Practise the interview before the interview"
        subheading="Most students get one shot at a company and no feedback when it goes wrong. Here you get as many rounds as you need, each one marked, so the real interview is not the first time you have answered the question."
        points={PRACTICE_POINTS}
        primary={{ text: 'Start practising free', href: studentPortalUrl('/signup') }}
        secondary={{ text: 'Student sign in', href: studentPortalUrl('/login') }}
        note="Already have a login from your college? Use Find Portal to reach your college's site."
        preview={<StudentPreview />}
        className="bg-black"
      />

      <PortalSpotlight
        id="get-hired"
        badge="Get Hired"
        icon={Briefcase}
        heading="Find the openings, then get found"
        subheading="Preparation only pays off if it reaches a recruiter. MyJobCoach brings the openings to you, keeps every application in one place, and lets approved companies search for you by skill."
        points={GET_HIRED_POINTS}
        primary={{ text: 'Create your free account', href: studentPortalUrl('/signup') }}
        secondary={SHOW_PRICING ? { text: 'See student plans', href: '#pricing' } : undefined}
        preview={<JobsPreview />}
        reverse
        className="bg-gray-950"
      />

      <HowItWorks
        id="how-it-works"
        className="bg-black"
        heading="From sign-up to offer letter"
        subheading="Three steps, one place, and the free plan is enough to get going today."
        steps={STEPS}
      />

      {SHOW_PRICING && (
        <PricingTable
          id="pricing"
          heading="Start free, upgrade when placement season does"
          subheading="Student plans are priced for students. Colleges and recruiters have their own."
          groups={PRICING_GROUPS}
        />
      )}

      <PortalSpotlight
        id="for-colleges"
        badge="For Colleges"
        icon={Building2}
        heading="Running a placement cell? There is a portal for that."
        subheading="Colleges get their own secure site on a MyJobCoach subdomain, with their staff, students and data kept apart from every other college — and every student on it gets the AI tools above."
        points={UNIVERSITY_POINTS}
        primary={{ text: 'Book a demo', href: 'mailto:help@myjobcoach.in?subject=MyJobCoach%20Demo%20-%20College' }}
        secondary={SHOW_PRICING ? { text: 'See plans for colleges', href: '#pricing' } : undefined}
        note="Already on MyJobCoach? Use Find Portal to reach your college’s site."
        preview={<UniversityPreview />}
        className="bg-black"
      />

      <PortalSpotlight
        id="for-recruiters"
        badge="For Recruiters"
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

      <footer className="border-t border-white/10 bg-black py-10">
        <div className="max-w-6xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-sm text-gray-500">
          <span>© {new Date().getFullYear()} MyJobCoach. All rights reserved.</span>
          <div className="flex items-center gap-5">
            <a href={studentPortalUrl('/signup')} className="text-blue-400 hover:text-blue-300">
              Students: start free →
            </a>
            <button onClick={() => setFinderOpen(true)} className="text-blue-400 hover:text-blue-300">
              Find your college portal →
            </button>
            <a href={recruiterPortalUrl('/signup')} className="text-blue-400 hover:text-blue-300">
              Recruiters: hire here →
            </a>
          </div>
        </div>
      </footer>

      {finderOpen && <FindPortalModal onClose={() => setFinderOpen(false)} />}
    </div>
  )
}
