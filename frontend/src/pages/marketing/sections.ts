import {
  Briefcase,
  Building2,
  GraduationCap,
  Home,
  IndianRupee,
  LayoutGrid,
  ListChecks,
  MessagesSquare,
  UserPlus,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

/**
 * The landing page's sections, in page order.
 *
 * Shared because two places navigate them and they must agree: Landing scrolls
 * to them, and MarketingShell (sign-in and signed-out policy pages) links
 * across to them on the apex. `id` is the section's element id on Landing.
 */
export interface MarketingSection {
  id: string
  name: string
  icon: LucideIcon
}

/** Set to false to hide the pricing section (and its nav item) again. */
export const SHOW_PRICING = true

export const MARKETING_SECTIONS: MarketingSection[] = [
  { id: 'hero', name: 'Home', icon: Home },
  { id: 'ai-tools', name: 'AI Tools', icon: LayoutGrid },
  { id: 'practice', name: 'Practice', icon: MessagesSquare },
  { id: 'get-hired', name: 'Get Hired', icon: Briefcase },
  { id: 'how-it-works', name: 'How It Works', icon: ListChecks },
  ...(SHOW_PRICING ? [{ id: 'pricing', name: 'Pricing', icon: IndianRupee }] : []),
  { id: 'for-colleges', name: 'Colleges', icon: Building2 },
  { id: 'for-recruiters', name: 'Recruiters', icon: GraduationCap },
]

/** The nav's last item, which signs a student up rather than scrolling. */
export const REGISTER_ITEM = { name: 'Register now', icon: UserPlus }
