export async function request(path, options) {
  const response = await fetch('/api' + path, options)
  if (!response.ok) {
    const error = new Error(response.statusText)
    error.status = response.status
    throw error
  }
  return response.json()
}

function post(path, data) {
  return request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
}

function encodePdf(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () =>
      resolve({
        filename: file.name,
        contentBase64: reader.result.split(',')[1],
      })
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
}

export async function createJob(files) {
  return post('/jobs', {
    registry: await encodePdf(files.registry),
    appraisal: await encodePdf(files.appraisal),
    mortgageList: await encodePdf(files.mortgageList),
  })
}

export const getJob = (id, signal) => request('/jobs/' + encodeURIComponent(id), { signal })
export const buildIndex = (id) => post('/jobs/' + encodeURIComponent(id) + '/rag/build')
export const ask = (id, message) => post('/jobs/' + encodeURIComponent(id) + '/chat', { message })
