export const documents = [
  { kind: 'registry', title: '등기부등본', description: '표제부와 을구의 권리 정보' },
  { kind: 'appraisal', title: '감정평가서', description: '토지·건물·기계기구 평가 명세' },
  { kind: 'mortgageList', title: '저당목록', description: '목록번호별 기계기구 정보' },
]

export function fileLabel(key) {
  const kind = key === 'mortgage_list' ? 'mortgageList' : key
  return documents.find((doc) => doc.kind === kind)?.title ?? key
}
