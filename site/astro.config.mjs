/** The shtum docs site: its sidebar and its inlined charts over the scaffold. */

import { defineSite } from './harness/define-site.mjs'
import { inlineCharts } from './src/inlineCharts.mjs'

const SIDEBAR = [
  {
    label: 'Start',
    items: [
      { label: 'What shtum is', slug: 'index' },
      { label: 'Your first scan', slug: 'start' },
    ],
  },
  {
    label: 'Guides',
    items: [
      { label: 'Scanning text and values', slug: 'guide/text-and-values' },
      { label: 'Classifying fields and dataframes', slug: 'guide/fields' },
      { label: 'Scanning files in CI', slug: 'guide/ci' },
      { label: 'Reading other languages', slug: 'guide/languages' },
      { label: 'Adding a detector', slug: 'guide/detectors' },
      { label: 'Installing and using the extras', slug: 'guide/extras' },
      { label: 'Measuring shtum on your own data', slug: 'guide/measuring' },
    ],
  },
  {
    label: 'Reference',
    items: [
      { label: 'Python API', slug: 'reference/api' },
      { label: 'Command line', slug: 'reference/cli' },
      { label: 'Entities', slug: 'reference/entities' },
      { label: 'Detectors', slug: 'reference/detectors' },
      { label: 'Language pack format', slug: 'packs' },
      { label: 'Config file format', slug: 'config' },
      { label: 'Measured accuracy', slug: 'accuracy' },
      { label: 'Measured speed', slug: 'speed' },
    ],
  },
  {
    label: 'How it works',
    items: [
      { label: 'From a value to a finding, from a field to a verdict', slug: 'how-it-works/flow' },
      { label: 'What each extra adds', slug: 'how-it-works/extras' },
      { label: 'The numbers behind a verdict', slug: 'how-it-works/numbers' },
      { label: 'Reading the accuracy page', slug: 'how-it-works/accuracy' },
    ],
  },
  {
    label: 'Internal',
    collapsed: true,
    items: [
      { label: 'Architecture', slug: 'architecture' },
      { label: 'Contributor guidelines', slug: 'guidelines' },
    ],
  },
]

export default defineSite({
  title: 'shtum',
  base: '/shtum',
  repository: 'https://github.com/jakubro/shtum',
  sidebar: SIDEBAR,
  remarkPlugins: [inlineCharts],
})
