<template>
  <div class="dashboard-wrapper">
    <div class="page-header">
      <h2>Business Overview</h2>
      <div class="date-filter">
        <span class="date-filter-label">Reporting period</span>
        <el-date-picker
          v-model="dateRange"
          type="daterange"
          value-format="YYYY-MM-DD"
          range-separator="to"
          start-placeholder="Start date"
          end-placeholder="End date"
          clearable
          @change="fetchDashboardData"
        />
        <span v-if="loading" class="loading-note">Loading dashboard...</span>
        <span v-else-if="!dateRange" class="date-hint">Default: most recent 30 days</span>
      </div>
    </div>

    <div v-if="errorMessage" class="dashboard-error">
      <el-alert :title="errorMessage" type="error" show-icon :closable="false" />
      <el-button type="primary" plain :loading="loading" @click="fetchDashboardData">
        Retry
      </el-button>
    </div>

    <el-row :gutter="20" class="metrics-row">
      <el-col :xs="24" :sm="12" :md="4">
        <el-card shadow="hover" class="metric-card">
          <div class="metric-title">Total Revenue</div>
          <div class="metric-value">
            {{ overview.total_revenue == null ? '--' : formatCurrency(overview.total_revenue) }}
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="4">
        <el-card shadow="hover" class="metric-card">
          <div class="metric-title">Completed Orders</div>
          <div class="metric-value">
            {{ overview.total_orders == null ? '--' : overview.total_orders }}
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="4">
        <el-card shadow="hover" class="metric-card">
          <div class="metric-title">Total Reservations</div>
          <div class="metric-value">
            {{ overview.total_reservations == null ? '--' : overview.total_reservations.toLocaleString() }}
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="4">
        <el-card shadow="hover" class="metric-card">
          <div class="metric-title">Avg Turnover</div>
          <div class="metric-value">
            {{ overview.availability?.table_turnover && overview.avg_turnover != null ? formatTurnover(overview.avg_turnover) : '--' }}
          </div>
          <div v-if="!overview.availability?.table_turnover" class="metric-note">
            Awaiting confirmed table count
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :md="4">
        <el-card shadow="hover" class="metric-card">
          <div class="metric-title">No-show Rate</div>
          <div class="metric-value">
            {{ overview.availability?.no_show_rate && overview.noshow_rate != null
              ? formatRate(overview.noshow_rate)
              : '--' }}
          </div>
          <div v-if="!overview.availability?.no_show_rate" class="metric-note">
            Reservation statistics unavailable
          </div>
          <div v-else-if="overview.noshow_rate == null" class="metric-note">
            No eligible completed or no-show reservations in this period
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20" class="charts-row">
      <el-col :xs="24" :md="12">
        <div ref="revenueChart" class="chart-container"></div>
      </el-col>
      <el-col :xs="24" :md="12">
        <div ref="turnoverChart" class="chart-container"></div>
      </el-col>
    </el-row>

    <el-row :gutter="20" class="charts-row">
      <el-col :span="24">
        <div ref="heatmapChart" class="chart-container tall-chart"></div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart, HeatmapChart, LineChart } from 'echarts/charts'
import {
  GraphicComponent,
  GridComponent,
  TitleComponent,
  TooltipComponent,
  VisualMapComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { ApiError, customerSession } from '../customerSession'

echarts.use([
  BarChart,
  CanvasRenderer,
  GraphicComponent,
  GridComponent,
  HeatmapChart,
  LineChart,
  TitleComponent,
  TooltipComponent,
  VisualMapComponent,
])

const overview = ref({})
const dateRange = ref(null)
const loading = ref(false)
const errorMessage = ref('')
let activeRequestId = 0
const revenueChart = ref(null)
const turnoverChart = ref(null)
const heatmapChart = ref(null)

let chartInstances = []

const formatCurrency = (value) => {
  const amount = Number(value)
  return Number.isFinite(amount)
    ? `$${amount.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : '--'
}

const formatTurnover = (value) => {
  const amount = Number(value)
  return Number.isFinite(amount) ? amount.toFixed(2) : '--'
}

const formatRate = (value) => {
  const rate = Number(value)
  return Number.isFinite(rate) ? `${(rate * 100).toFixed(1)}%` : '--'
}

const fetchDashboardData = async () => {
  const requestId = ++activeRequestId
  loading.value = true
  errorMessage.value = ''

  try {
    const baseUrl = '/analytics'
    const params = new URLSearchParams()
    if (dateRange.value?.[0]) params.set('start_date', dateRange.value[0])
    if (dateRange.value?.[1]) params.set('end_date', dateRange.value[1])
    const query = params.toString()
    const suffix = query ? `?${query}` : ''

    // Use the shared membership session so cookie restoration, in-memory
    // bearer tokens, CSRF-aware refresh and cross-tab session changes stay
    // consistent with the sign-in flow introduced in PR #86.
    const [summary, revenue, turnover, heatmap] = await Promise.all([
      customerSession.request(`${baseUrl}/summary${suffix}`),
      customerSession.request(`${baseUrl}/revenue${suffix}`),
      customerSession.request(`${baseUrl}/table-turnover${suffix}`),
      customerSession.request(`${baseUrl}/demand-heatmap${suffix}`)
    ])

    if (requestId !== activeRequestId) return

    overview.value = summary || {}

    renderRevenueChart(revenue || [])
    renderTurnoverChart(turnover || [])
    renderHeatmapChart(heatmap || [])
  } catch (error) {
    if (requestId === activeRequestId) {
      overview.value = {}
      renderRevenueChart([])
      renderTurnoverChart([])
      renderHeatmapChart([])
      errorMessage.value = error instanceof ApiError
        ? error.message
        : 'Unable to load dashboard data. Check your connection and manager access, then retry.'
      console.error('Dashboard data fetch failed:', error)
    }
  } finally {
    if (requestId === activeRequestId) {
      loading.value = false
    }
  }
}

const createChart = (element, option) => {
  if (!element) return
  const chart = echarts.getInstanceByDom(element) || echarts.init(element)
  chart.setOption(option, true)
  if (!chartInstances.includes(chart)) {
    chartInstances.push(chart)
  }
}

const renderRevenueChart = (data) => {
  createChart(revenueChart.value, {
    title: { text: 'Revenue Trend', left: 'center' },
    tooltip: { trigger: 'axis' },
    grid: { left: '14%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: { type: 'category', data: data.map(item => item.date) },
    yAxis: {
      type: 'value',
      name: 'Revenue',
      nameLocation: 'middle',
      nameGap: 42,
      nameRotate: 90,
    },
    graphic: data.length ? [] : [{
      type: 'text',
      left: 'center',
      top: 'middle',
      style: {
        text: 'No revenue recorded for this period',
        fill: '#94a3b8',
        fontSize: 14
      }
    }],
    series: [{
      name: 'Revenue',
      data: data.map(item => item.revenue),
      type: 'line',
      smooth: true,
      areaStyle: { opacity: 0.2 },
      itemStyle: { color: '#3b82f6' }
    }]
  })
}

const renderTurnoverChart = (data) => {
  createChart(turnoverChart.value, {
    title: { text: 'Table Turnover Rate', left: 'center' },
    tooltip: { trigger: 'axis' },
    grid: { left: '14%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: { type: 'category', data: data.map(item => item.date) },
    yAxis: {
      type: 'value',
      name: 'Seatings / Table',
      nameLocation: 'middle',
      nameGap: 42,
      nameRotate: 90,
    },
    graphic: data.length ? [] : [{
      type: 'text',
      left: 'center',
      top: 'middle',
      style: {
        text: 'Awaiting confirmed table count from M8',
        fill: '#94a3b8',
        fontSize: 14
      }
    }],
    series: [{
      name: 'Turnover',
      data: data.map(item => item.turnover),
      type: 'bar',
      itemStyle: { color: '#10b981' },
      barWidth: '40%'
    }]
  })
}

const renderHeatmapChart = (data) => {
  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
  const hours = Array.from({ length: 24 }, (_, index) => `${index}:00`)
  const heatData = data.map(item => [item.hour, item.weekday - 1, item.demand])
  const maxDemand = Math.max(1, ...data.map(item => Number(item.demand) || 0))

  createChart(heatmapChart.value, {
    title: { text: 'Hourly Demand Heatmap', left: 'center' },
    tooltip: { position: 'top' },
    grid: { height: '70%', top: '10%' },
    xAxis: { type: 'category', data: hours, splitArea: { show: true } },
    yAxis: { type: 'category', data: days, splitArea: { show: true } },
    visualMap: {
      min: 0,
      max: maxDemand,
      calculable: true,
      orient: 'horizontal',
      left: 'center',
      bottom: '0%',
      inRange: { color: ['#e0f2fe', '#7dd3fc', '#38bdf8', '#0284c7'] }
    },
    graphic: data.length ? [] : [{
      type: 'text',
      left: 'center',
      top: 'middle',
      style: {
        text: 'No demand recorded for this period',
        fill: '#94a3b8',
        fontSize: 14
      }
    }],
    series: [{
      name: 'Demand',
      type: 'heatmap',
      data: heatData,
      label: { show: false },
      emphasis: { itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0, 0, 0, 0.5)' } }
    }]
  })
}

const handleResize = () => {
  chartInstances.forEach(chart => chart.resize())
}

onMounted(() => {
  fetchDashboardData()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  activeRequestId += 1
  window.removeEventListener('resize', handleResize)
  chartInstances.forEach(chart => chart.dispose())
  chartInstances = []
})
</script>

<style scoped>
.dashboard-wrapper {
  padding: 24px;
  background-color: #f8fafc;
  min-height: 100vh;
}
.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
.page-header h2 {
  margin-bottom: 24px;
  color: #1e293b;
  font-weight: 600;
}
.date-filter {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 24px;
}
.date-filter-label,
.date-hint,
.loading-note {
  font-size: 13px;
  color: #64748b;
}
.dashboard-error {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 24px;
}
.dashboard-error .el-alert {
  flex: 1;
}
.metrics-row {
  margin-bottom: 24px;
}
.metric-card {
  text-align: center;
  border-radius: 8px;
}
.metric-title {
  font-size: 14px;
  color: #64748b;
  margin-bottom: 8px;
}
.metric-value {
  font-size: 24px;
  font-weight: 700;
  color: #0f172a;
}
.metric-note {
  margin-top: 6px;
  font-size: 11px;
  color: #94a3b8;
}
.charts-row {
  margin-bottom: 24px;
}
.chart-container {
  height: 350px;
  background: #ffffff;
  border-radius: 8px;
  padding: 16px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}
.tall-chart {
  height: 420px;
}
</style>
