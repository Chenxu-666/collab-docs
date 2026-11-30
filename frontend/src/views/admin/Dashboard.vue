<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import AppIcon from '@/components/AppIcon.vue'

const router = useRouter()
const userStore = useUserStore()

const cards = [
  { key: 'docs', icon: 'doc', title: '文档管理', desc: '上传 / 替换 / 删除 / 在线查看 Word', to: '/admin/docs', color: '#3b82f6' },
  { key: 'library', icon: 'image', title: '图片库', desc: '上传参考图 · 自定义标签 · 相册', to: '/admin/library', color: '#10b981' },
  { key: 'pitfalls', icon: 'warn', title: '避坑指南', desc: '卡片记录 · 标签分类 · 发布置顶', to: '/admin/pitfalls', color: '#f59e0b' },
  { key: 'recycle', icon: 'trash', title: '回收站', desc: '恢复或彻底删除已删除内容', to: '/admin/recycle', color: '#ef4444' }
]
</script>

<template>
  <div class="page-anim">
    <div class="page-head">
      <div>
        <h2>你好，{{ userStore.user?.display_name }}</h2>
        <div class="desc">装修共享网站 · 管理端工作台</div>
      </div>
    </div>

    <div class="stat-grid">
      <div v-for="c in cards" :key="c.key" class="card stat" @click="router.push(c.to)">
        <div class="k"><span class="dot" :style="{ background: c.color, boxShadow: `0 0 0 4px ${c.color}22` }"></span>{{ c.title }}</div>
        <div class="v" :style="{ color: c.color }"><AppIcon :name="c.icon" :size="30" /></div>
        <div class="t">{{ c.desc }}</div>
        <span class="go">进入 →</span>
      </div>
    </div>

    <div class="card" style="padding:20px">
      <div style="font-weight:600;margin-bottom:10px">使用说明</div>
      <div style="color:var(--sub);font-size:13.5px;line-height:2">
        · 用户端（公开首页）无需登录，只能查看已发布内容。<br>
        · 文档支持上传 docx / pdf，可在线渲染排版查看，替换文件即生成新版本。<br>
        · 参考图片支持自定义标签，上传时点击选择已有标签即可归组。<br>
        · 避坑指南以卡片记录，打上标签后用户端可按标签分类浏览。
      </div>
    </div>
  </div>
</template>
