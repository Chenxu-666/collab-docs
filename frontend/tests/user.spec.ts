import { describe, it, expect, beforeEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useUserStore } from '@/stores/user'
import api from '@/api'

describe('user store', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
  })

  it('初始未登录状态：无 token、未登录', () => {
    const store = useUserStore()
    expect(store.isLoggedIn).toBe(false)
    expect(store.token).toBe('')
    expect(store.user).toBeNull()
  })

  it('从 localStorage 恢复登录态', () => {
    localStorage.setItem('cd_token', 'persisted-token')
    localStorage.setItem('cd_user', JSON.stringify({ id: 1, username: 'jingjing', role: 'admin', display_name: '管理员', status: 'active' }))
    setActivePinia(createPinia())
    const store = useUserStore()
    expect(store.isLoggedIn).toBe(true)
    expect(store.token).toBe('persisted-token')
    expect(store.isAdmin).toBe(true)
  })

  it('isAdmin 识别 admin 角色；普通角色不是', () => {
    localStorage.setItem('cd_user', JSON.stringify({ id: 2, username: 'guest', role: 'user', display_name: '访客', status: 'active' }))
    setActivePinia(createPinia())
    const store = useUserStore()
    expect(store.isAdmin).toBe(false)
  })

  it('login 成功后保存 token 与用户信息', async () => {
    const store = useUserStore()
    const spy = vi.spyOn(api, 'post').mockResolvedValue({
      data: { access_token: 'tok-123', user: { id: 1, username: 'jingjing', role: 'admin', display_name: '管理员', status: 'active' } }
    })
    const data = await store.login('jingjing', 'pw')
    expect(data.access_token).toBe('tok-123')
    expect(store.token).toBe('tok-123')
    expect(store.isAdmin).toBe(true)
    expect(localStorage.getItem('cd_token')).toBe('tok-123')
    spy.mockRestore()
  })

  it('logout 清空 token、用户与本地存储', () => {
    localStorage.setItem('cd_token', 'tok')
    localStorage.setItem('cd_user', JSON.stringify({ id: 1, username: 'jingjing', role: 'admin', display_name: '管理员', status: 'active' }))
    setActivePinia(createPinia())
    const store = useUserStore()
    store.logout()
    expect(store.token).toBe('')
    expect(store.user).toBeNull()
    expect(localStorage.getItem('cd_token')).toBeNull()
    expect(localStorage.getItem('cd_user')).toBeNull()
  })
})
