import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import BehaviorAnalysisView from '@/views/BehaviorAnalysisView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/behavior-analysis', name: 'behavior-analysis', component: BehaviorAnalysisView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
