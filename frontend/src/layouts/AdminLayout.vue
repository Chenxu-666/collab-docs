<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const sideOpen = ref(false)

const navItems = computed(() => [
  { key: 'dashboard', ico: 'dashboard', label: '工作台', to: '/admin/dashboard' },
  { key: 'admin-docs', ico: 'doc', label: '文档管理', to: '/admin/docs' },
  { key: 'admin-library', ico: 'image', label: '图片库', to: '/admin/library' },
  { key: 'admin-pitfalls', ico: 'warn', label: '避坑指南', to: '/admin/pitfalls' },
  { key: 'recycle', ico: 'trash', label: '回收站', to: '/admin/recycle' }
])

const crumbMap: Record<string, string> = {
  dashboard: '工作台', 'admin-docs': '文档管理', 'admin-library': '图片库',
  'admin-pitfalls': '避坑指南', recycle: '回收站', 'admin-doc-preview': '文档预览'
}
const crumb = computed(() => crumbMap[route.name as string] || '')

const avatarText = '管'
const roleLabel = '管理员'

function go(to: string) {
  sideOpen.value = false
  router.push(to)
}
function toggleSide() { sideOpen.value = !sideOpen.value }
function logout() {
  userStore.logout()
  router.push('/login')
}
</script>

<template>
  <div class="layout">
    <transition name="fade"><div v-if="sideOpen" class="mask" @click="toggleSide"></div></transition>
    <aside class="sidebar" :class="{ open: sideOpen }">
      <div class="brand">
        <div class="logo">装</div>
        <b>装修共享·管理端</b>
      </div>
      <nav class="nav">
        <div v-for="n in navItems" :key="n.key" class="nav-item"
             :class="{ active: route.name === n.key }" @click="go(n.to)">
          <span class="ico"><AppIcon :name="n.ico" /></span>{{ n.label }}
        </div>
      </nav>
      <div class="side-foot">
        <div class="user-chip">
          <div class="avatar">{{ avatarText }}</div>
          <div class="meta"><b>{{ userStore.user?.display_name }}</b><span>{{ roleLabel }}</span></div>
          <button class="icon-btn" title="退出登录" @click="logout"><AppIcon name="log-out" /></button>
        </div>
      </div>
    </aside>

    <div class="main">
      <div class="topbar">
        <button class="hamburger" @click="toggleSide"><AppIcon name="menu" :size="22" /></button>
        <span class="crumb">{{ crumb }}</span>
        <button class="switch-btn" @click="router.push('/home')"><AppIcon name="external" :size="15" /><span class="switch-txt">查看公开首页</span></button>
      </div>
      <div class="content">
        <router-view />
      </div>
    </div>
  </div>
</template>

<style scoped>
.pending-dot {
  width: 7px; height: 7px; border-radius: 50%; background: var(--danger);
  margin-left: auto;
}
.switch-btn { display: inline-flex; align-items: center; gap: 6px; }
@media (max-width: 768px) {
  .switch-txt { display: none; }
  .switch-btn { width: 36px; height: 36px; padding: 0; justify-content: center; }
}
</style>
