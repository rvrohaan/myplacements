import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { User } from '@/types'
import api from '@/lib/api'

interface AuthState {
  user: User | null
  token: string | null
  login: (email: string, password: string) => Promise<User>
  studentLogin: (rollNumber: string, password: string) => Promise<User>
  resetPassword: (newPassword: string) => Promise<void>
  acceptInvite: (token: string, password: string) => Promise<User>
  /** Confirming an independent student's email signs them straight in. */
  /** Confirm a self-sign-up: a student's (default) or an employer's. */
  verifyEmail: (token: string, kind?: 'student' | 'employer') => Promise<User>
  logout: () => void
  isAuthenticated: () => boolean
  mustResetPassword: () => boolean
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      token: null,
      login: async (email, password) => {
        const { data } = await api.post('/auth/login', { email, password })
        localStorage.setItem('token', data.access_token)
        set({ user: data.user, token: data.access_token })
        return data.user as User
      },
      studentLogin: async (rollNumber, password) => {
        const { data } = await api.post('/auth/student/login', {
          roll_number: rollNumber,
          password,
        })
        localStorage.setItem('token', data.access_token)
        set({ user: data.user, token: data.access_token })
        return data.user as User
      },
      // Redeeming an invite link both sets the password and signs you in, so
      // it lands a session exactly like login does.
      acceptInvite: async (token, password) => {
        const { data } = await api.post(`/auth/invite/${encodeURIComponent(token)}/accept`, {
          new_password: password,
        })
        localStorage.setItem('token', data.access_token)
        set({ user: data.user, token: data.access_token })
        return data.user as User
      },
      verifyEmail: async (token, kind = 'student') => {
        const { data } = await api.post(`/auth/${kind}/verify`, { token })
        localStorage.setItem('token', data.access_token)
        set({ user: data.user, token: data.access_token })
        return data.user as User
      },
      resetPassword: async (newPassword) => {
        const { data } = await api.post('/auth/reset-password', { new_password: newPassword })
        set({ user: data })
      },
      logout: () => {
        localStorage.removeItem('token')
        set({ user: null, token: null })
      },
      isAuthenticated: () => !!get().token,
      mustResetPassword: () => !!get().user?.must_reset_password,
    }),
    { name: 'auth-storage', partialize: (s) => ({ user: s.user, token: s.token }) }
  )
)
