import { defineStore } from 'pinia'
import api from '@/api'
import { readStoredUser } from '@/utils/session'

interface UserInfo {
  id: number
  username: string
  display_name: string
  role: string
  status: string
}

export const useUserStore = defineStore('user', {
  state: () => ({
    token: localStorage.getItem('cd_token') || '',
    user: readStoredUser()
  }),
  getters: {
    isAdmin: (s) => s.user?.role === 'admin' || s.user?.role === 'super_admin',
    isLoggedIn: (s) => !!s.token
  },
  actions: {
    async login(username: string, password: string) {
      const { data } = await api.post('/auth/login', { username, password })
      this.token = data.access_token
      this.user = data.user
      localStorage.setItem('cd_token', data.access_token)
      localStorage.setItem('cd_user', JSON.stringify(data.user))
      return data
    },
    logout() {
      this.token = ''
      this.user = null
      localStorage.removeItem('cd_token')
      localStorage.removeItem('cd_user')
    }
  }
})
