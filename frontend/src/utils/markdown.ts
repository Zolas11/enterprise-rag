/**
 * 轻量级 Markdown 渲染器（无外部依赖）
 * 支持：标题、粗体、斜体、代码块、行内代码、列表、表格、引用、链接、分隔线
 */

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}

function renderInline(text: string): string {
  let result = escapeHtml(text)
  // 行内代码
  result = result.replace(/`([^`]+)`/g, '<code class="md-inline-code">$1</code>')
  // 粗体
  result = result.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  // 斜体
  result = result.replace(/\*([^*]+)\*/g, '<em>$1</em>')
  // 链接 [text](url)
  result = result.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
  return result
}

export function renderMarkdown(text: string): string {
  if (!text) return ''
  const lines = text.split('\n')
  let html = ''
  let inCodeBlock = false
  let codeLang = ''
  let codeContent = ''
  let inTable = false
  let tableHeader: string[] = []
  let inList = false
  let listType = 'ul'
  let inQuote = false

  const closeList = () => {
    if (inList) {
      html += `</${listType}>`
      inList = false
    }
  }

  const closeTable = () => {
    if (inTable) {
      html += '</tbody></table>'
      inTable = false
      tableHeader = []
    }
  }

  const closeQuote = () => {
    if (inQuote) {
      html += '</blockquote>'
      inQuote = false
    }
  }

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]

    // 代码块
    if (line.trim().startsWith('```')) {
      if (inCodeBlock) {
        html += `<pre class="md-code-block${codeLang ? ' lang-' + escapeHtml(codeLang) : ''}"><code>${escapeHtml(codeContent)}</code></pre>`
        inCodeBlock = false
        codeContent = ''
        codeLang = ''
      } else {
        closeList()
        closeTable()
        closeQuote()
        inCodeBlock = true
        codeLang = line.trim().slice(3)
      }
      continue
    }
    if (inCodeBlock) {
      codeContent += line + '\n'
      continue
    }

    // 空行
    if (line.trim() === '') {
      closeList()
      closeTable()
      closeQuote()
      continue
    }

    // 标题
    const headingMatch = line.match(/^(#{1,6})\s+(.+)$/)
    if (headingMatch) {
      closeList()
      closeTable()
      closeQuote()
      const level = headingMatch[1].length
      html += `<h${level} class="md-heading md-h${level}">${renderInline(headingMatch[2])}</h${level}>`
      continue
    }

    // 分隔线
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(line.trim())) {
      closeList()
      closeTable()
      closeQuote()
      html += '<hr class="md-hr">'
      continue
    }

    // 表格行
    if (line.includes('|') && line.trim().startsWith('|')) {
      const cells = line.trim().split('|').filter((_c, idx, arr) => idx > 0 && idx < arr.length - 1).map(c => c.trim())
      // 检查是否是分隔行
      if (cells.every(c => /^[-:]+$/.test(c))) {
        continue
      }
      if (!inTable) {
        closeList()
        closeQuote()
        inTable = true
        tableHeader = cells
        html += '<table class="md-table"><thead><tr>'
        for (const h of tableHeader) {
          html += `<th>${renderInline(h)}</th>`
        }
        html += '</tr></thead><tbody>'
      } else {
        html += '<tr>'
        for (const c of cells) {
          html += `<td>${renderInline(c)}</td>`
        }
        html += '</tr>'
      }
      continue
    } else {
      closeTable()
    }

    // 引用
    if (line.trim().startsWith('>')) {
      if (!inQuote) {
        closeList()
        inQuote = true
        html += '<blockquote class="md-quote">'
      }
      html += `<p>${renderInline(line.trim().slice(1).trim())}</p>`
      continue
    } else {
      closeQuote()
    }

    // 无序列表
    const ulMatch = line.match(/^[-*+]\s+(.+)$/)
    if (ulMatch) {
      if (!inList || listType !== 'ul') {
        closeList()
        inList = true
        listType = 'ul'
        html += '<ul class="md-list">'
      }
      html += `<li>${renderInline(ulMatch[1])}</li>`
      continue
    }

    // 有序列表
    const olMatch = line.match(/^\d+\.\s+(.+)$/)
    if (olMatch) {
      if (!inList || listType !== 'ol') {
        closeList()
        inList = true
        listType = 'ol'
        html += '<ol class="md-list">'
      }
      html += `<li>${renderInline(olMatch[1])}</li>`
      continue
    }

    // 普通段落
    closeList()
    closeTable()
    closeQuote()
    html += `<p class="md-paragraph">${renderInline(line)}</p>`
  }

  // 关闭未闭合的块
  if (inCodeBlock) {
    html += `<pre class="md-code-block"><code>${escapeHtml(codeContent)}</code></pre>`
  }
  closeList()
  closeTable()
  closeQuote()

  return html
}
