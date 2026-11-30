<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { publicApi } from '@/api'
import AppIcon from '@/components/AppIcon.vue'

const cards = ref<any[]>([])
const tags = ref<{ name: string; count: number }[]>([])
const q = ref('')
const activeTag = ref('')
const detail = ref<any>(null)

function fmtDate(t: string) {
  const d = new Date(t)
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`
}

async function load() {
  try {
    const { data } = await publicApi.get('/pitfalls', { params: { q: q.value, tag: activeTag.value } })
    cards.value = data
  } catch { /* ignore */ }
}
async function loadTags() {
  try { tags.value = (await publicApi.get('/pitfalls/tags')).data } catch { /* ignore */ }
}
function pickTag(name: string) {
  activeTag.value = activeTag.value === name ? '' : name
  load()
}
function clear() { q.value = ''; activeTag.value = ''; load() }

onMounted(() => { load(); loadTags() })
watch(activeTag, load)
</script>

<template>
  <div class="page-anim">
    <div class="page-head">
      <div>
        <h2>避坑指南</h2>
        <div class="desc">装修路上的经验教训，按标签分类查看</div>
      </div>
    </div>

    <div class="search-row">
      <input v-model="q" class="input" style="max-width:280px" placeholder="搜索避坑经验…" @input="load" />
    </div>

    <div v-if="tags.length" class="tag-tabs">
      <button class="tag-tab" :class="{ active: !activeTag }" @click="activeTag = ''">全部</button>
      <button v-for="t in tags" :key="t.name" class="tag-tab" :class="{ active: activeTag === t.name }"
              @click="pickTag(t.name)">
        {{ t.name }}<span class="cnt">{{ t.count }}</span>
      </button>
    </div>

    <div class="card-grid">
      <div v-for="p in cards" :key="p.id" class="pit-card" :class="{ pinned: p.is_pinned }" @click="detail = p">
        <div class="pc-top">
          <div class="pc-tags">
            <span v-for="t in p.tags" :key="t" class="tag-chip">{{ t }}</span>
          </div>
          <span v-if="p.is_pinned" class="pin-flag"><AppIcon name="pin" :size="13" /></span>
        </div>
        <div v-if="p.title" class="pc-title">{{ p.title }}</div>
        <div class="pc-content">{{ p.content }}</div>
        <div class="pc-date"><AppIcon name="calendar" :size="13" /> {{ fmtDate(p.created_at) }}</div>
      </div>

      <div v-if="!cards.length" class="empty" style="grid-column:1/-1">
        <div class="big"><AppIcon name="warn" :size="40" /></div>
        <div>没有符合条件的避坑卡片</div>
        <button v-if="q || activeTag" class="btn btn-ghost btn-sm" style="margin-top:14px" @click="clear">清空筛选</button>
      </div>
    </div>

    <!-- 详情 -->
    <div v-if="detail" class="modal-mask" @click.self="detail = null">
      <div class="modal" style="width:560px">
        <div class="modal-head"><b>{{ detail.title || '避坑经验' }}</b><button class="icon-btn" @click="detail = null">✕</button></div>
        <div class="modal-body">
          <div class="dt-tags">
            <span v-for="t in detail.tags" :key="t" class="tag-chip">{{ t }}</span>
          </div>
          <div class="dt-time"><AppIcon name="calendar" :size="14" /> {{ fmtDate(detail.created_at) }}</div>
          <p class="dt-content">{{ detail.content }}</p>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.search-row { margin-bottom: 14px; }
.tag-tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 20px; }
.tag-tab {
  display: inline-flex; align-items: center; gap: 7px; padding: 7px 15px; border-radius: 999px;
  background: #fff; border: 1px solid var(--border-strong); color: var(--sub); font-size: 13px;
  cursor: pointer; transition: all var(--dur) var(--ease); font-family: inherit;
}
.tag-tab:hover { border-color: var(--primary); color: var(--primary); }
.tag-tab.active { background: linear-gradient(135deg, #4f8df7, #3b82f6); border-color: transparent; color: #fff; box-shadow: var(--shadow-primary); }
.tag-tab .cnt { font-size: 11px; opacity: .75; background: rgba(0,0,0,.08); border-radius: 999px; padding: 0 7px; }
.tag-tab.active .cnt { background: rgba(255,255,255,.25); }

.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
.pit-card {
  background: var(--card); border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: var(--shadow-sm); padding: 18px 18px 14px; display: flex; flex-direction: column; gap: 12px;
  cursor: pointer; position: relative; overflow: hidden;
  transition: box-shadow var(--dur) var(--ease), transform var(--dur) var(--ease);
}
.pit-card:hover { box-shadow: var(--shadow-lg); transform: translateY(-3px); }
.pit-card.pinned::before {
  content: ""; position: absolute; top: 0; left: 0; right: 0; height: 3px;
  background: linear-gradient(90deg, #60a5fa, #3b82f6);
}
.pc-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 22px; }
.pc-tags { display: flex; gap: 6px; flex-wrap: wrap; }
.tag-chip {
  display: inline-flex; align-items: center; gap: 5px; padding: 3px 10px; border-radius: 999px;
  background: var(--primary-soft); color: var(--primary); font-size: 12px; font-weight: 500; line-height: 1.5;
}
.pin-flag { color: var(--primary); display: inline-flex; flex: none; }
.pc-title { font-size: 15.5px; font-weight: 600; line-height: 1.4; }
.pc-content {
  color: var(--text-2); font-size: 13.5px; line-height: 1.75; white-space: pre-wrap;
  display: -webkit-box; -webkit-line-clamp: 6; -webkit-box-orient: vertical; overflow: hidden; flex: 1;
}
.pc-date { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--muted); }

.dt-tags { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }
.dt-time { display: inline-flex; align-items: center; gap: 5px; font-size: 12.5px; color: var(--sub); margin-bottom: 14px; }
.dt-content { line-height: 1.9; color: var(--text-2); white-space: pre-wrap; font-size: 14px; }
</style>
