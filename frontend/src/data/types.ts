/** 工作台的记录、分页结果与操作回执。 */

export type ReleaseReceipt = {
  receipt_no: string
  entry_id: number
  救护对象: string
  发现地点: string
  放归计划: string
  放归经办人: string
  放归日期: string
  康复状态: string | null
}

export type ReleaseTodo = {
  todo_no: string
  entry_id: number
  救护对象: string
  plan: string
  handler: string
  plan_date: string
  status: string
  created_at: string
  receipt_no?: string
}

export type TodoReview = {
  todo: ReleaseTodo
  entry_id: number
  救护对象: string
  status: string
  rehab_ready: boolean
  subject_match: boolean
  can_continue: boolean
  follow_up_ready: boolean
  receipt_no: string | null
  message: string
}

export type Eligibility = {
  eligible: boolean
  subject: string
  receipt_no: string | null
  message: string
}

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  historical?: boolean
  release_receipt?: ReleaseReceipt | null
  release_todo?: ReleaseTodo | null
  放归回执编号?: string
  [field: string]: string | number | boolean | object | null | undefined
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | null
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
