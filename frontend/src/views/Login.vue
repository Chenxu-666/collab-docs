<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { useUiStore } from '@/stores/ui'

const router = useRouter()
const userStore = useUserStore()
const ui = useUiStore()

const username = ref('')
const password = ref('')
const loading = ref(false)

async function submit() {
  if (!username.value.trim() || !password.value) { ui.toast('请输入账号和密码', 'error'); return }
  loading.value = true
  try {
    await userStore.login(username.value.trim(), password.value)
    ui.toast('登录成功，欢迎回来')
    router.push('/admin/dashboard')
  } catch (e: any) {
    ui.toast(e.message || '登录失败', 'error')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-bg"></div>
    <div class="login-card">
      <div class="login-logo"><div class="logo">装</div></div>
      <h1>装修共享网站 · 管理端</h1>
      <p class="sub">管理员登录，维护文档与参考图片</p>

      <form @submit.prevent="submit">
        <div class="field">
          <label>账号</label>
          <input v-model="username" class="input" placeholder="请输入账号" autocomplete="username" />
        </div>
        <div class="field">
          <label>密码</label>
          <input v-model="password" type="password" class="input" placeholder="请输入密码" autocomplete="current-password" />
        </div>
        <button class="btn btn-primary btn-lg login-btn" type="submit" :disabled="loading">
          {{ loading ? '登录中…' : '登 录' }}
        </button>
      </form>

      <div class="reg-row"><router-link to="/home">← 返回公开首页</router-link></div>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh; display: flex; align-items: center; justify-content: center;
  position: relative; overflow: hidden;
}
.login-bg {
  position: absolute; inset: 0;
  background:
    radial-gradient(900px 500px at 12% -8%, rgba(96,165,250,.28), transparent 60%),
    radial-gradient(800px 500px at 100% 110%, rgba(59,130,246,.22), transparent 60%),
    linear-gradient(160deg, #f2f7ff 0%, #f7fafd 55%, #eef4fd 100%);
}
.login-card {
  position: relative; z-index: 2; width: 400px; max-width: calc(100vw - 32px);
  background: rgba(255,255,255,.86); backdrop-filter: blur(14px);
  border: 1px solid rgba(255,255,255,.9); border-radius: 22px;
  padding: 44px 40px 34px; box-shadow: var(--shadow-lg);
  animation: scaleIn .4s var(--ease);
}
.login-logo { display: flex; justify-content: center; margin-bottom: 18px; }
.login-logo .logo {
  width: 56px; height: 56px; border-radius: 16px;
  background: linear-gradient(135deg, #60a5fa, #3b82f6);
  color: #fff; display: flex; align-items: center; justify-content: center;
  font-size: 28px; box-shadow: var(--shadow-primary);
}
h1 { text-align: center; font-size: 20px; letter-spacing: .5px; }
.sub { text-align: center; color: var(--sub); font-size: 13px; margin: 8px 0 26px; }
.login-btn { width: 100%; margin-top: 4px; }
.reg-row { text-align: center; font-size: 13px; color: var(--sub); margin-top: 18px; }
.reg-row a { color: var(--primary); }
@media (max-width: 768px) {
  .login-card { padding: 32px 24px 26px; border-radius: 18px; }
  h1 { font-size: 18px; }
}
</style>
