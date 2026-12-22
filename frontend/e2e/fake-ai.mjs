// Servidor mínimo compatível com /chat/completions, para testar a integração sem chave nem custo.
import { createServer } from 'node:http'

const review = {
  summary: 'O maior risco está no acesso ao banco.',
  items: [
    {
      issue_ids: ['A1'],
      priority: 1,
      title: 'Resolva primeiro o achado mais grave',
      explanation: 'Ele permite que uma entrada externa mude o comportamento do programa.',
      consequence: 'Dados podem vazar.',
      recommendation: 'Valide a entrada antes de usá-la.',
      example: 'execute(sql, [name])',
      confidence: 'high',
    },
    {
      issue_ids: ['A999'],
      priority: 2,
      title: 'Item que cita um achado inexistente',
      explanation: 'Deve ser descartado.',
      consequence: '',
      recommendation: '',
      example: '',
      confidence: 'low',
    },
  ],
}

createServer(async (request, response) => {
  let body = ''
  for await (const part of request) body += part
  if (request.method !== 'POST') return response.end('ok')
  const { response_format: format, messages } = JSON.parse(body)
  const answers = {
    ReviewOutput: review,
    ChatOutput: {
      answer: `Resposta simulada para ${messages.length - 1} mensagem [S1].`,
      source_ids: ['S1'],
      sufficient: true,
    },
    _Ping: { ok: true },
  }
  response.setHeader('Content-Type', 'application/json')
  response.end(
    JSON.stringify({
      choices: [{ message: { content: JSON.stringify(answers[format.json_schema.name]) } }],
      usage: { prompt_tokens: 1200, completion_tokens: 80 },
    }),
  )
}).listen(Number(process.argv[2]), '127.0.0.1')
