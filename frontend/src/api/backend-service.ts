import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// 跨模块数据流 API
export async function buildMigrationFromLocations(trackIndividual: string): Promise<any> {
  const response = await request(`/api/cross/migration/from-locations?track_individual=${encodeURIComponent(trackIndividual)}`)
  if (!response.ok) throw new Error('迁徙路线生成失败')
  return await response.json()
}

export async function analyzeBehavior(speciesName: string): Promise<any> {
  const response = await request(`/api/cross/analysis/from-behavior?species_name=${encodeURIComponent(speciesName)}`)
  if (!response.ok) throw new Error('行为分析失败')
  return await response.json()
}

export async function triggerThreatFromPatrol(patrolId: number): Promise<any> {
  const response = await request(`/api/cross/threat/from-patrol/${patrolId}`, { method: 'POST' })
  if (!response.ok) throw new Error('威胁评估触发失败')
  return await response.json()
}

export async function updateSpeciesFromCensus(censusId: number): Promise<any> {
  const response = await request(`/api/cross/species/from-census/${censusId}`, { method: 'POST' })
  if (!response.ok) throw new Error('普查同步失败')
  return await response.json()
}

export async function linkRescueToSpecies(rescueId: number): Promise<any> {
  const response = await request(`/api/cross/species/from-rescue/${rescueId}`, { method: 'POST' })
  if (!response.ok) throw new Error('救护关联失败')
  return await response.json()
}

export async function checkDeviceLocations(deviceCode: string): Promise<any> {
  const response = await request(`/api/cross/locations/from-device?device_code=${encodeURIComponent(deviceCode)}`)
  if (!response.ok) throw new Error('设备信号检查失败')
  return await response.json()
}

export async function createResearchFromGenetic(sampleId: number): Promise<any> {
  const response = await request(`/api/cross/research/from-genetic/${sampleId}`, { method: 'POST' })
  if (!response.ok) throw new Error('研究成果生成失败')
  return await response.json()
}

export async function buildAnnualSummary(year: number): Promise<any> {
  const response = await request(`/api/cross/annual-summary?year=${year}`)
  if (!response.ok) throw new Error('年度总结生成失败')
  return await response.json()
}

export async function loadDataQuality(): Promise<any> {
  const response = await request('/api/cross/overview/data-quality')
  if (!response.ok) throw new Error('数据质量概览读取失败')
  return await response.json()
}

// 行为分析报告：缺数口径的有效样次、签发快照与个体数补报回执。
export async function getEffectiveSamples(species = ''): Promise<any> {
  const query = species ? `?species=${encodeURIComponent(species)}` : ''
  const response = await request(`/api/behavior-analysis/effective-samples${query}`)
  if (!response.ok) throw new Error('有效样次清单读取失败')
  return await response.json()
}

export async function getPendingSupplements(): Promise<any> {
  const response = await request('/api/behavior-analysis/pending-supplements')
  if (!response.ok) throw new Error('待补清单读取失败')
  return await response.json()
}

export async function publishBehaviorReport(species = '', title?: string): Promise<any> {
  const response = await request('/api/behavior-analysis/reports', {
    method: 'POST',
    body: JSON.stringify({ species: species || null, title: title || null }),
  })
  if (!response.ok) throw new Error('分析报告签发失败')
  return await response.json()
}

export async function listBehaviorReports(): Promise<any> {
  const response = await request('/api/behavior-analysis/reports')
  if (!response.ok) throw new Error('分析报告列表读取失败')
  return await response.json()
}

export async function getBehaviorReport(reportId: number): Promise<any> {
  const response = await request(`/api/behavior-analysis/reports/${reportId}`)
  if (!response.ok) throw new Error('分析报告回查失败')
  return await response.json()
}

export async function submitCountSupplement(observationId: number, value: string): Promise<any> {
  const response = await request(
    `/api/behavior-analysis/observations/${observationId}/supplement`,
    { method: 'POST', body: JSON.stringify({ value: value === '' ? null : value }) },
  )
  if (!response.ok) throw new Error('个体数补报受理失败')
  return await response.json()
}

export async function getReceipt(receiptNo: string): Promise<any> {
  const response = await request(`/api/behavior-analysis/receipts/${encodeURIComponent(receiptNo)}`)
  if (!response.ok) throw new Error('回执查询失败')
  return await response.json()
}

export async function listReceipts(): Promise<any> {
  const response = await request('/api/behavior-analysis/receipts')
  if (!response.ok) throw new Error('回执列表读取失败')
  return await response.json()
}
