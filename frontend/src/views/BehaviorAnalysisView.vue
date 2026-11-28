<template>
  <section class="page behavior-analysis" data-testid="behavior-analysis">
    <header class="page-head">
      <div>
        <h2>行为分析报告</h2>
        <p class="page-desc">
          按有效计数样次核对群体均值：缺数样次保留行为频次但不进均值分母，实际记录的 0 照常参与算数；
          全部缺数时不写假均值。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="publish-report" type="button" :disabled="publishing" @click="publish">
          {{ publishing ? '签发中…' : '签发分析报告' }}
        </button>
      </div>
    </header>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>观测对象</span>
        <input v-model="species" data-testid="species-filter" placeholder="按观测对象检索，留空取全部" />
      </label>
      <button class="btn" data-testid="query-effective" type="submit">核对有效样次</button>
    </form>

    <p v-if="errorMessage" class="error-text">{{ errorMessage }}</p>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">观测样次总量（含缺数）</span>
        <strong class="stat-value" data-testid="stat-sample-count">{{ effective?.stats.sample_count ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">有效计数样次（均值分母）</span>
        <strong class="stat-value" data-testid="stat-valid-count">{{ effective?.stats.valid_sample_count ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">缺数样次</span>
        <strong class="stat-value" data-testid="stat-missing-count">{{ effective?.stats.missing_sample_count ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">群体均值</span>
        <strong class="stat-value" data-testid="stat-avg">
          {{ effective && effective.mean_available ? effective.avg_group_size : '不可计算（全部缺数）' }}
        </strong>
      </article>
    </div>

    <div v-if="effective" class="stat-row">
      <article class="stat-card">
        <span class="stat-label">行为频次（缺数样次照常计入）</span>
        <strong class="stat-value">{{ frequencyText }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">参与个体总数（仅有效样次）</span>
        <strong class="stat-value">{{ effective.stats.total_participants }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">可提交统计</span>
        <strong class="stat-value" :data-testid="effective.can_submit ? 'can-submit-yes' : 'can-submit-no'">
          {{ effective.can_submit ? '可提交' : '无有效计数，均值指标需改签' }}
        </strong>
      </article>
    </div>

    <h3>有效样次清单（报告与观测清单按此取数）</h3>
    <table class="data-table" data-testid="valid-table">
      <thead>
        <tr><th>观测ID</th><th>行为类型</th><th>参与个体数</th><th>计数状态</th><th>当前状态</th></tr>
      </thead>
      <tbody>
        <tr v-for="item in effective?.stats.valid_samples ?? []" :key="item.observation_id">
          <td>{{ item.observation_id }}</td>
          <td>{{ item['行为类型'] }}</td>
          <td>{{ item['参与个体数'] === 0 ? '0（实际记录）' : item['参与个体数'] }}</td>
          <td>{{ item['计数状态'] }}</td>
          <td>{{ item.status }}</td>
        </tr>
        <tr v-if="!(effective?.stats.valid_samples.length)">
          <td colspan="5" class="empty-state">暂无有效计数样次，不能写出群体均值</td>
        </tr>
      </tbody>
    </table>

    <h3>缺数样次（保留频次，不进均值分母）</h3>
    <table class="data-table" data-testid="missing-table">
      <thead>
        <tr><th>观测ID</th><th>行为类型</th><th>原始记载</th><th>计数状态</th><th>当前状态</th></tr>
      </thead>
      <tbody>
        <tr v-for="item in effective?.stats.missing_samples ?? []" :key="item.observation_id">
          <td>{{ item.observation_id }}</td>
          <td>{{ item['行为类型'] }}</td>
          <td>{{ item['原始记载'] || '（空）' }}</td>
          <td><span class="badge badge-missing">缺数</span></td>
          <td>{{ item.status }}</td>
        </tr>
        <tr v-if="!(effective?.stats.missing_samples.length)">
          <td colspan="5" class="empty-state">没有缺数样次</td>
        </tr>
      </tbody>
    </table>

    <h3>已签发报告（点击回查历史快照，补报不覆盖已发布统计）</h3>
    <table class="data-table" data-testid="reports-table">
      <thead>
        <tr><th>版本</th><th>标题</th><th>签发时间</th><th>均值分母</th><th>群体均值</th><th>签发指引</th><th>操作</th></tr>
      </thead>
      <tbody>
        <tr v-for="report in reports" :key="report.report_id">
          <td>v{{ report.version }}</td>
          <td>{{ report.title }}</td>
          <td>{{ report.published_at }}</td>
          <td data-testid="report-denominator">{{ report.snapshot.valid_sample_count }}</td>
          <td>{{ report.mean_available ? report.avg_group_size : '无（全部缺数）' }}</td>
          <td>{{ report.signing_guidance.can_sign ? '可整体签发' : `可签部分：${report.signing_guidance.partial_signable.join('、')}；需改签` }}</td>
          <td><button class="link" type="button" @click="lookupReport(report.report_id)">回查</button></td>
        </tr>
        <tr v-if="!reports.length">
          <td colspan="7" class="empty-state">尚未签发报告，先核对有效样次再签发</td>
        </tr>
      </tbody>
    </table>

    <div v-if="lookedUp" class="modal-backdrop" data-testid="report-detail">
      <div class="modal">
        <h3>报告 v{{ lookedUp.version }} 回查（签发凭据）</h3>
        <p>有效计数样次：{{ lookedUp.valid_sample_ids.join('、') || '无' }}</p>
        <p>缺数样次：{{ lookedUp.missing_sample_ids.join('、') || '无' }}</p>
        <p>实际 0 样次：{{ lookedUp.zero_sample_ids.join('、') || '无' }}</p>
        <p>群体均值：{{ lookedUp.mean_available ? lookedUp.avg_group_size : '不可计算（全部缺数）' }}</p>
        <p>行为频次：{{ frequencyOf(lookedUp.snapshot.behavior_frequency) }}</p>
        <p>下一版入口：{{ lookedUp.signing_guidance.next_version_entry }}</p>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="lookedUp = null">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  getEffectiveSamples,
  listBehaviorReports,
  getBehaviorReport,
  publishBehaviorReport,
} from '@/api/backend-service'

type SampleDetail = {
  observation_id: number
  status: string
  ['计数状态']: string
  ['参与个体数']: number | null
  ['原始记载']: string
  ['行为类型']: string
}

type EffectivePayload = {
  can_submit: boolean
  mean_available: boolean
  avg_group_size: number | null
  stats: {
    sample_count: number
    valid_sample_count: number
    missing_sample_count: number
    total_participants: number
    behavior_frequency: Record<string, number>
    valid_samples: SampleDetail[]
    missing_samples: SampleDetail[]
  }
}

type ReportRow = {
  report_id: number
  version: number
  title: string
  published_at: string
  mean_available: boolean
  avg_group_size: number | null
  valid_sample_ids: number[]
  missing_sample_ids: number[]
  zero_sample_ids: number[]
  snapshot: { valid_sample_count: number; behavior_frequency: Record<string, number> }
  signing_guidance: { can_sign: boolean; partial_signable: string[]; next_version_entry: string }
}

const species = ref('')
const effective = ref<EffectivePayload | null>(null)
const reports = ref<ReportRow[]>([])
const lookedUp = ref<ReportRow | null>(null)
const errorMessage = ref('')
const publishing = ref(false)

const frequencyText = computed(() => frequencyOf(effective.value?.stats.behavior_frequency ?? {}))

function frequencyOf(distribution: Record<string, number>): string {
  return Object.entries(distribution).map(([name, count]) => `${name} ${count}`).join('；') || '无'
}

async function reload() {
  errorMessage.value = ''
  try {
    const [effectivePayload, reportsPayload] = await Promise.all([
      getEffectiveSamples(species.value.trim()),
      listBehaviorReports(),
    ])
    effective.value = effectivePayload
    reports.value = reportsPayload.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '分析数据读取失败'
  }
}

async function publish() {
  publishing.value = true
  errorMessage.value = ''
  try {
    await publishBehaviorReport(species.value.trim())
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '报告签发失败'
  } finally {
    publishing.value = false
  }
}

async function lookupReport(reportId: number) {
  try {
    lookedUp.value = await getBehaviorReport(reportId)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '报告回查失败'
  }
}

onMounted(reload)
</script>
