/** Replaces a local SVG image with the file's markup, so the page's theme reaches the chart. */

import { readFileSync } from 'node:fs'
import path from 'node:path'

export function inlineCharts() {
  return (tree, file) => {
    for (const image of images(tree)) {
      if (image.url.endsWith('.svg') && !image.url.startsWith('http')) {
        const svg = readFileSync(path.resolve(path.dirname(file.path), image.url), 'utf-8')

        image.type = 'html'
        image.value = svg.trim()
      }
    }
  }
}

function* images(node) {
  if (node.type === 'image') {
    yield node
  }

  for (const child of node.children ?? []) {
    yield* images(child)
  }
}
