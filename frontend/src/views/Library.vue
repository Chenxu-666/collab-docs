<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { publicApi } from '@/api'
import AppIcon from '@/components/AppIcon.vue'

const albums = ref<any[]>([])
const images = ref<any[]>([])
const tags = ref<any[]>([])
const activeAlbum = ref(0)
const activeTag = ref(0)
const thumbs = ref<Record<number, string>>({})

const lb = ref(false)
const lbIndex = ref(0)
const lbUrl = ref('')

const filtered = computed(() => images.value.filter((i) => {
  if (activeAlbum.value !== 0 && i.album_id !== activeAlbum.value) return false
  if (activeTag.value !== 0 && !(i.tag_ids || []).includes(activeTag.value)) return false
  return true
}))

async function load() {
  try {
    const [a, im, t] = await Promise.all([publicApi.get('/albums'), publicApi.get('/images'), publicApi.get('/tags')])
    albums.value = a.data
    images.value = im.data
    tags.value = t.data
    images.value.forEach((img: any) => loadThumb(img))
  } catch { /* ignore */ }
}

async function loadThumb(img: any) {
  try {
    const res = await publicApi.get(`/images/${img.id}/thumb`, { responseType: 'blob' })
    thumbs.value[img.id] = URL.createObjectURL(res.data)
  } catch { /* ignore */ }
}

async function openLb(i: number) {
  lbIndex.value = i
  lb.value = true
  lbUrl.value = ''
  const img = filtered.value[i]
  try {
    const res = await publicApi.get(`/images/${img.id}/file`, { responseType: 'blob' })
    lbUrl.value = URL.createObjectURL(res.data)
  } catch { /* ignore */ }
}
function stepLb(d: number) {
  const n = (lbIndex.value + d + filtered.value.length) % filtered.value.length
  openLb(n)
}

function onKey(e: KeyboardEvent) { if (e.key === 'Escape') lb.value = false }

watch(lb, (v) => {
  if (v) { document.body.style.overflow = 'hidden'; window.addEventListener('keydown', onKey) }
  else { document.body.style.overflow = ''; window.removeEventListener('keydown', onKey) }
})

onBeforeUnmount(() => {
  document.body.style.overflow = ''
  window.removeEventListener('keydown', onKey)
})

onMounted(load)
</script>

<template>
  <div class="page-anim">
    <div class="page-head">
      <div>
        <h2>图片库</h2>
        <div class="desc">装修参考图集中展示，按相册 / 标签筛选，点击查看大图</div>
      </div>
    </div>

    <div class="album-tabs">
      <button class="album-tab" :class="{ active: activeAlbum === 0 }" @click="activeAlbum = 0">全部</button>
      <button v-for="a in albums" :key="a.id" class="album-tab"
              :class="{ active: activeAlbum === a.id }" @click="activeAlbum = a.id">{{ a.name }}</button>
    </div>

    <div v-if="tags.length" class="album-tabs" style="margin-top:8px">
      <button class="tag-chip" :class="{ on: activeTag === 0 }" @click="activeTag = 0">全部标签</button>
      <button v-for="t in tags" :key="t.id" class="tag-chip"
              :class="{ on: activeTag === t.id }" @click="activeTag = t.id">{{ t.name }}</button>
    </div>

    <div class="photo-grid">
      <div v-for="(img, i) in filtered" :key="img.id" class="ph-card" @click="openLb(i)">
        <div class="ph-thumb">
          <img v-if="thumbs[img.id]" :src="thumbs[img.id]" :alt="img.title" />
          <div v-else style="color:var(--muted);font-size:13px">加载中…</div>
        </div>
        <div class="ph-info">
          <span class="t">{{ img.title }}</span>
          <span v-if="img.tags?.length" class="tag-chips">
            <span v-for="t in img.tags" :key="t.id" class="tag-chip sm">{{ t.name }}</span>
          </span>
        </div>
      </div>
    </div>
    <div v-if="!filtered.length" class="empty"><div class="big"><AppIcon name="image" :size="40" /></div>该分类暂无图片</div>

    <div v-if="lb" class="lightbox" @click.self="lb = false">
      <button class="lb-close" @click="lb = false">✕</button>
      <div class="lb-stage" @click.self="lb = false">
        <button class="lb-arrow lb-prev" @click="stepLb(-1)">‹</button>
        <img v-if="lbUrl" class="lb-img" :src="lbUrl" :alt="filtered[lbIndex]?.title" />
        <button class="lb-arrow lb-next" @click="stepLb(1)">›</button>
      </div>
      <div class="lb-cap">
        <b>{{ filtered[lbIndex]?.title }}</b>
        <span v-if="filtered[lbIndex]?.description">{{ filtered[lbIndex]?.description }} · </span>
        <span>{{ lbIndex + 1 }} / {{ filtered.length }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tag-chip {
  padding: 5px 13px; border-radius: 999px; border: 1px solid var(--border-strong);
  background: #fff; color: var(--sub); font-size: 13px; cursor: pointer;
  transition: all var(--dur) var(--ease);
}
.tag-chip.on { background: var(--primary); border-color: var(--primary); color: #fff; }
.tag-chip.sm { padding: 2px 9px; font-size: 12px; cursor: default; }
.tag-chips { display: flex; gap: 4px; flex-wrap: wrap; }
.ph-info { align-items: flex-start; }
</style>
