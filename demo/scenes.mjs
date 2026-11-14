/**
 * The walkthrough: what is said, and what is on screen while it is said.
 *
 * Each scene has one narration line and an optional `run` that drives the app.
 * The narration is synthesised first, so the recorder knows exactly how long to
 * hold each scene - the video waits for the voice, never the other way round.
 *
 * `ui` is the helper set built in tools/record.mjs: go, click, hover, spotlight,
 * scroll, wait, type.
 */

export const BASE = "http://demo.localhost:5173";

export const ACCOUNTS = {
  head: { email: "head@demo.edu", password: "demo1234" },
  officer: { email: "priya@demo.edu", password: "demo1234" },
  student: { roll: "CS26014", password: "demo1234" },
};

export const scenes = [
  // ---------------------------------------------------------------- opening
  {
    id: "01-intro",
    chapter: "MyPlacement.AI",
    card: {
      title: "MyPlacement.AI",
      subtitle: "A guided tour of the placement management system",
    },
    narration:
      "This is MyPlacement dot A.I., a placement management system for engineering colleges. " +
      "Over the next few minutes we will walk through every screen, and more importantly, " +
      "how to read what each one is telling you.",
    async run(page, ui) {
      await ui.go("/login");
      await ui.wait(1200);
    },
  },
  {
    id: "02-login",
    chapter: "Signing in",
    narration:
      "Every college gets its own address and its own portal, so staff only ever see their own college's data. " +
      "There are three kinds of sign-in: staff, students, and the platform console. " +
      "We will start as Doctor Anjali Rao, the placement head.",
    async run(page, ui) {
      await ui.spotlight("text=Meridian Institute of Technology", "The college's own branded portal");
      await ui.wait(2500);
      await ui.clearSpotlight();
      await ui.type('input[type="email"]', "head@demo.edu");
      await ui.type('input[type="password"]', "demo1234");
      await ui.wait(600);
      await ui.click('button[type="submit"]');
      await page.waitForURL(/\/(dashboard)?$/, { timeout: 15000 }).catch(() => {});
      await ui.wait(2500);
    },
  },

  // -------------------------------------------------------------- dashboard
  {
    id: "03-nav",
    chapter: "Finding your way around",
    narration:
      "Everything lives in the sidebar on the left. It stays collapsed to icons until you point at it, " +
      "and it only shows the sections your role is allowed to open. " +
      "A placement officer signing in here would see a shorter list than the head does.",
    async run(page, ui) {
      await ui.go("/dashboard");
      await ui.wait(1500);
      await ui.hover(".sidebar");
      await ui.wait(4000);
      await ui.hoverAway();
      await ui.wait(1200);
    },
  },
  {
    id: "04-dashboard-today",
    chapter: "Dashboard · Team progress",
    narration:
      "The dashboard opens on team progress. The top strip is today at a glance: " +
      "who has filed their daily update and who has not, with a reminder button beside each name, " +
      "and the job openings the system found on the web in the last twenty four hours.",
    async run(page, ui) {
      await ui.scroll(0);
      await ui.spotlight("text=Today's updates", "Who has reported in today");
      await ui.wait(4500);
      await ui.clearSpotlight();
      await ui.spotlight("text=New openings", "Openings discovered overnight");
      await ui.wait(3500);
      await ui.clearSpotlight();
    },
  },
  {
    id: "05-dashboard-kpis",
    chapter: "Dashboard · The four numbers",
    narration:
      "Below that are the four numbers a placement head is asked about. " +
      "Officers, companies allocated, outreach in the last thirty days, and offers landed. " +
      "Read the small grey line under each one - that is where the warnings live: " +
      "companies nobody owns, follow-ups already overdue, and officer leads waiting on a review.",
    async run(page, ui) {
      await ui.scroll(560);
      await ui.wait(5000);
      await ui.spotlight("text=/follow-ups overdue/", "The warning under the number");
      await ui.wait(4000);
      await ui.clearSpotlight();
    },
  },
  {
    id: "06-workload",
    chapter: "Dashboard · Workload balance",
    narration:
      "Workload balance answers a question spreadsheets never do: is the work shared fairly? " +
      "Each officer's bar is their share of the load right now - open companies, drives about to run, and follow-ups owed. " +
      "An equal share would be thirty three percent each. Here one officer is carrying more than half.",
    async run(page, ui) {
      await ui.scrollToText("Workload balance");
      await ui.wait(6000);
      await ui.spotlight("text=/point gap between the busiest/", "The gap, stated in words");
      await ui.wait(4500);
      await ui.clearSpotlight();
    },
  },
  {
    id: "07-officer-progress",
    chapter: "Dashboard · Officer progress",
    narration:
      "Underneath, officer progress compares them side by side - companies owned, outreach logged, drives run and offers won. " +
      "Switch to target attainment to see the same people against the targets they were set, " +
      "and use the table view when you want the exact figures rather than the shape.",
    async run(page, ui) {
      await ui.scrollToText("Officer progress");
      await ui.wait(4000);
      await ui.selectByText("Workload & results", "Target attainment");
      await ui.wait(4500);
      await ui.click("button:has-text('Table')");
      await ui.wait(4000);
    },
  },
  {
    id: "08-college-overview",
    chapter: "Dashboard · College overview",
    narration:
      "The second tab steps back to the whole college. " +
      "What the numbers say is the system reading your own data and telling you what stands out: " +
      "the batch is fifty percent placed, and the pipeline loses most companies between first contact and an actual drive. " +
      "Write it up turns those findings into a paragraph you can paste into a report.",
    async run(page, ui) {
      await ui.scroll(0);
      await ui.click("text=College overview");
      await ui.wait(3000);
      await ui.spotlight("text=What the numbers say", "Findings computed from your data");
      await ui.wait(6000);
      await ui.clearSpotlight();
      await ui.scroll(500);
      await ui.wait(3000);
    },
  },

  // -------------------------------------------------------------- companies
  {
    id: "09-companies",
    chapter: "Companies",
    narration:
      "Companies is the relationship register. Status is the important column: " +
      "priority means this one matters most, active means they are recruiting, " +
      "dormant means they used to come and have stopped. " +
      "Each row also shows who added the company, and how many roles they are currently hiring for.",
    async run(page, ui) {
      await ui.go("/companies");
      await ui.wait(3500);
      await ui.spotlight("tr:has-text('Infosys')", "Priority · two open roles");
      await ui.wait(4500);
      await ui.clearSpotlight();
      await ui.spotlight("tr:has-text('Wipro')", "Dormant · nobody has called in months");
      await ui.wait(3500);
      await ui.clearSpotlight();
    },
  },
  {
    id: "10-company-review",
    chapter: "Companies · Officer leads",
    narration:
      "When an officer finds a company themselves, it lands here marked for review, " +
      "with approve and decline buttons instead of the usual view link. " +
      "Nothing goes out to that company until the head approves it - " +
      "which is how you let officers hunt without losing control of who the college is talking to.",
    async run(page, ui) {
      await ui.scrollToText("Juspay");
      await ui.spotlight("tr:has-text('Juspay')", "Added by an officer, awaiting review");
      await ui.wait(7000);
      await ui.clearSpotlight();
    },
  },
  {
    id: "11-company-tools",
    chapter: "Companies · Bulk tools",
    narration:
      "Along the top: export the list to Excel, import one from a spreadsheet using the template provided, " +
      "and auto-assign, which proposes which officer should own which company " +
      "based on region, sector, existing relationships and current workload. " +
      "It proposes - you review every line before anything is applied.",
    async run(page, ui) {
      await ui.scroll(0);
      await ui.wait(1500);
      await ui.spotlight("button:has-text('Auto-Assign')", "AI allocation - proposes, never applies");
      await ui.wait(7000);
      await ui.clearSpotlight();
    },
  },
  {
    id: "12-company-detail",
    chapter: "Company profile",
    narration:
      "Open a company and you get the whole relationship on one page. " +
      "The H R contacts panel is the part to watch: each contact carries the next thing you owe them, " +
      "in the officer's own words, and the date it is due. " +
      "That is the detail that usually disappears when an officer hands over.",
    async run(page, ui) {
      await ui.clickRowAction("Infosys", "View");
      await ui.wait(3500);
      await ui.spotlight("text=HR Contacts", "What we owe them, and when");
      await ui.wait(6500);
      await ui.clearSpotlight();
    },
  },
  {
    id: "13-company-roles",
    chapter: "Company profile · Roles & AI",
    narration:
      "Below it sits the company's standing catalogue of roles - package, openings, eligibility and the closing date. " +
      "The buttons at the top right are the assistants: build a profile of the company, " +
      "pull together likely interview and exam questions, or ask for a shortlist of students who fit a role.",
    async run(page, ui) {
      await ui.scrollToText("Job Roles & Openings");
      await ui.wait(5000);
      await ui.scroll(0);
      await ui.spotlight("button:has-text('Suggest students')", "Shortlist by fit, with the evidence shown");
      await ui.wait(5000);
      await ui.clearSpotlight();
    },
  },

  // ------------------------------------------------------------ hr contacts
  {
    id: "14-hr-contacts",
    chapter: "HR Contacts",
    narration:
      "The H R contacts page is every contact across every company in one list, sorted by what is most overdue. " +
      "The counters at the top are the quick read: how many are overdue, how many are due this week, " +
      "and how many have never been contacted at all.",
    async run(page, ui) {
      await ui.go("/hr-contacts");
      await ui.wait(3500);
      await ui.spotlight("text=Overdue", "Start here");
      await ui.wait(4500);
      await ui.clearSpotlight();
    },
  },
  {
    id: "15-hr-scores",
    chapter: "HR Contacts · Two scores",
    narration:
      "There are deliberately two scores side by side. Engagement is computed from the evidence - " +
      "how often you talk, how often they reply, how recently. " +
      "Relationship is the officer's own one to five judgement. " +
      "When a contact is polite but never delivers, those two numbers disagree, and that disagreement is the useful signal.",
    async run(page, ui) {
      await ui.scroll(320);
      await ui.wait(6000);
      await ui.spotlight("th:has-text('Engagement')", "Computed from logged contact");
      await ui.wait(4000);
      await ui.clearSpotlight();
      await ui.spotlight("th:has-text('Relationship')", "The officer's own read");
      await ui.wait(4000);
      await ui.clearSpotlight();
    },
  },

  // --------------------------------------------------------- communications
  {
    id: "16-communications",
    chapter: "Communications",
    narration:
      "Every call, mail, meeting and message is logged here as a timeline. " +
      "Each entry names the officer who made it and whether a reply came back, " +
      "so outreach can be credited to a person rather than to the office in general. " +
      "The pending follow-ups tab is the same data turned into a to-do list.",
    async run(page, ui) {
      await ui.go("/communications");
      await ui.wait(4000);
      await ui.spotlight("text=/Logged by/", "Who made the contact");
      await ui.wait(4000);
      await ui.clearSpotlight();
      await ui.click("text=Pending follow-ups");
      await ui.wait(4500);
    },
  },

  // --------------------------------------------------------------- students
  {
    id: "17-students",
    chapter: "Students",
    narration:
      "The students register. Every column across the top is also a filter - branch, batch, placement status, " +
      "risk band, C G P A, backlogs, and whether their login has been switched on. " +
      "Stack two or three of them and you have your working list in seconds.",
    async run(page, ui) {
      await ui.go("/students");
      await ui.wait(3500);
      await ui.selectByText("All Status", "Unplaced");
      await ui.wait(2500);
      await ui.selectByText("Any CGPA", "7+ CGPA");
      await ui.wait(4000);
    },
  },
  {
    id: "18-students-risk",
    chapter: "Students · Risk and readiness",
    narration:
      "Two columns are computed for you. Readiness is a score out of a hundred built from C G P A, backlogs and skills. " +
      "Risk turns that into low, medium or high - high risk means this student needs help now, not in March. " +
      "Gap report opens a personalised plan for the student in front of you.",
    async run(page, ui) {
      await ui.spotlight("th:has-text('RISK')", "Who needs attention first");
      await ui.wait(6500);
      await ui.clearSpotlight();
      await ui.spotlight("text=Gap report", "Per-student improvement plan");
      await ui.wait(4000);
      await ui.clearSpotlight();
    },
  },

  // ----------------------------------------------------------------- drives
  {
    id: "19-drives",
    chapter: "Drives",
    narration:
      "Drives are the campus events themselves. Each card shows the date, the mode, the package, " +
      "the eligibility bar and how many students applied. " +
      "The tabs at the top split them into upcoming, ongoing and completed, which is usually how you want to look at them.",
    async run(page, ui) {
      await ui.go("/drives");
      await ui.wait(4500);
      await ui.click("text=upcoming");
      await ui.wait(3500);
      await ui.click("text=completed");
      await ui.wait(3000);
    },
  },
  {
    id: "20-drive-detail",
    chapter: "Drive · The funnel",
    narration:
      "Inside a drive, the interview rounds panel is the funnel. " +
      "For each round you record how many appeared and how many cleared, and the system shows the percentage. " +
      "Reading down the rounds tells you where you are losing students - " +
      "if most of them fall at aptitude, that is a training problem, not a placement problem.",
    async run(page, ui) {
      await ui.clickCard("Associate Software Engineer");
      await ui.wait(3500);
      await ui.spotlight("text=Interview Rounds", "Where students are being lost");
      await ui.wait(7500);
      await ui.clearSpotlight();
    },
  },
  {
    id: "21-drive-applicants",
    chapter: "Drive · Applicants",
    narration:
      "Below the funnel is every applicant with their round-by-round result and their current status. " +
      "You can change a status by hand, or upload the sheet the company sends back " +
      "and let the system match the roll numbers and move everybody at once.",
    async run(page, ui) {
      await ui.scrollToText("Applicants");
      await ui.wait(6000);
      await ui.spotlight("text=Upload", "Bulk update from the company's own sheet");
      await ui.wait(3500);
      await ui.clearSpotlight();
    },
  },

  // ----------------------------------------------------------------- offers
  {
    id: "22-offers",
    chapter: "Offers",
    narration:
      "Offers is the ledger of what actually came of all that. " +
      "The strip across the top separates offers made from offers accepted, joined and dropped out - " +
      "and a dropout after joining is the number nobody tracks and everybody gets asked about. " +
      "Median package sits here too, next to the average, because the two rarely agree.",
    async run(page, ui) {
      await ui.go("/offers");
      await ui.wait(4000);
      await ui.spotlight("text=Median package", "Median, not just average");
      await ui.wait(5000);
      await ui.clearSpotlight();
      await ui.wait(2500);
    },
  },

  // --------------------------------------------------------------- officers
  {
    id: "23-officers",
    chapter: "Officers",
    narration:
      "The officers page is where allocation is set up. " +
      "Each officer gets a region, the sectors they know, and targets for companies and offers. " +
      "The number on the card is how many companies they currently own. " +
      "Those targets are what the dashboard's attainment view measures against.",
    async run(page, ui) {
      await ui.go("/officers");
      await ui.wait(6500);
    },
  },

  // ------------------------------------------------------------ daily cycle
  {
    id: "24-daily-digest",
    chapter: "Daily digest",
    narration:
      "Officers file a short update at the end of each day, and this is the leadership side of it. " +
      "Filed, on time, late, and not filed - with a reminder button against anybody missing. " +
      "Activity for the day is measured from the system itself, and compared with the usual, " +
      "so an unusual day stands out rather than needing to be noticed.",
    async run(page, ui) {
      await ui.go("/daily-digest");
      await ui.wait(4000);
      await ui.spotlight("text=Needs your attention", "Who is missing, and what is stuck");
      await ui.wait(5500);
      await ui.clearSpotlight();
      await ui.scroll(420);
      await ui.wait(4000);
    },
  },

  // ------------------------------------------------------------------ radar
  {
    id: "25-radar",
    chapter: "Opportunity radar",
    narration:
      "The opportunity radar searches the web once a day for fresher and internship openings across India. " +
      "Each result carries a confidence level and the source it came from, " +
      "and anything the system could not verify against a real posting is flagged rather than hidden. " +
      "Add the ones worth chasing to your companies; dismiss the rest and they stop coming back.",
    async run(page, ui) {
      await ui.go("/opportunities");
      await ui.wait(4500);
      await ui.spotlight("text=/confidence/", "How solid the find is");
      await ui.wait(5000);
      await ui.clearSpotlight();
      await ui.scroll(400);
      await ui.wait(3500);
    },
  },

  // --------------------------------------------------------------- training
  {
    id: "26-training",
    chapter: "Training",
    narration:
      "Training modules record what the college actually teaches, and who completed what. " +
      "The teaches line matters more than it looks: " +
      "when a student finishes a module, the skills it teaches are added to that student as verified, " +
      "so a trained skill is never confused with one somebody simply claimed.",
    async run(page, ui) {
      await ui.go("/training");
      await ui.wait(4000);
      await ui.spotlight("text=/^Teaches:/", "Completion becomes verified skill");
      await ui.wait(7000);
      await ui.clearSpotlight();
    },
  },

  // -------------------------------------------------------- analytics/report
  {
    id: "27-analytics",
    chapter: "Analytics",
    narration:
      "Analytics is the same data drawn as charts, split by placement, offers, students, companies, H R and drives. " +
      "The C T C distribution is worth a look every season - " +
      "it shows how many students sit in each package band, which is the honest version of average package.",
    async run(page, ui) {
      await ui.go("/analytics");
      await ui.wait(5000);
      await ui.scroll(420);
      await ui.wait(4000);
      // Scoped to the page body: "Drives" is also a sidebar link.
      await ui.click("main button:has-text('Drives')");
      await ui.wait(3500);
    },
  },
  {
    id: "28-reports",
    chapter: "Reports",
    narration:
      "Reports are the ready-made ones an accreditation submission asks for - " +
      "placement evidence year by year, branch-wise breakdowns, package analysis, students still seeking, " +
      "training effectiveness, company conversion. " +
      "Pick one, choose how many batches to include, and download it as an Excel file.",
    async run(page, ui) {
      await ui.go("/reports");
      await ui.wait(5000);
      await ui.click("text=Company conversion");
      await ui.wait(4500);
      await ui.spotlight("text=Download .xlsx", "Straight to Excel");
      await ui.wait(3000);
      await ui.clearSpotlight();
    },
  },

  // ----------------------------------------------------------------- people
  {
    id: "29-people",
    chapter: "People & access",
    narration:
      "People is where accounts are created. " +
      "Roles decide what each person can open - a placement officer sees only the companies allocated to them, " +
      "while the head sees everything. " +
      "New staff are sent a single-use link to set their own password; nobody types a temporary one into a chat.",
    async run(page, ui) {
      await ui.go("/people");
      await ui.wait(4500);
      await ui.spotlight("th:has-text('ROLE')", "Role decides what opens");
      await ui.wait(4000);
      await ui.clearSpotlight();
      await ui.spotlight("text=Send link", "Single-use password-setup link");
      await ui.wait(3500);
      await ui.clearSpotlight();
    },
  },

  // ---------------------------------------------------------------- student
  {
    id: "30-student-login",
    chapter: "The student portal",
    narration:
      "Students get their own side of the same system. They sign in with their roll number, not an email address, " +
      "and they only ever see themselves. Here is Sanjana, from the twenty twenty six batch.",
    async run(page, ui) {
      await ui.logout();
      await ui.go("/login");
      await ui.wait(1500);
      await ui.click("button:has-text('student')");
      await ui.wait(800);
      await ui.type('input[type="text"]', "CS26014");
      await ui.type('input[type="password"]', "demo1234");
      await ui.wait(500);
      await ui.click('button[type="submit"]');
      await ui.wait(4000);
    },
  },
  {
    id: "31-student-dashboard",
    chapter: "Student portal · Readiness",
    narration:
      "A student sees the same readiness score and risk band the placement office sees - " +
      "no separate version of the truth. " +
      "Their skills are listed with where each one came from: earned in training, added by the placement office, " +
      "or added by the student themselves. A student cannot delete a skill they did not add.",
    async run(page, ui) {
      // Scroll before the first wait, so the cue - and the voice with it -
      // lands once the skills panel is actually on screen.
      await ui.scrollToText("My skills");
      await ui.wait(7500);
      await ui.spotlight("text=/Trained/", "Provenance, kept visible");
      await ui.wait(4000);
      await ui.clearSpotlight();
    },
  },
  {
    id: "32-student-tools",
    chapter: "Student portal · The four tools",
    narration:
      "Four things a student can do here. Practice runs an A I mock interview and screening questions. " +
      "Skill gaps compares them against the roles they want and gives them a plan. " +
      "Resume review reads their resume and says what is missing. " +
      "And browse drives lets them apply to anything they are eligible for, without walking to the placement office.",
    async run(page, ui) {
      await ui.scroll(0);
      await ui.wait(3000);
      await ui.spotlight("text=What do you want to do?", "Everything the student can act on");
      await ui.wait(6000);
      await ui.clearSpotlight();
      await ui.click("text=Browse jobs & drives");
      await ui.wait(5000);
    },
  },

  // ---------------------------------------------------------------- closing
  {
    id: "33-close",
    chapter: "That's the tour",
    card: {
      title: "MyPlacement.AI",
      subtitle: "Companies · Students · Drives · Offers · Officers · Reports",
    },
    narration:
      "That is the whole system. Companies and the people inside them, students and how ready they are, " +
      "drives and what came of them, the officers doing the work, and the reports at the end of it. " +
      "Everything on screen is computed from what your own team has entered - nothing is invented.",
    async run(page, ui) {
      await ui.wait(2000);
    },
  },
];
