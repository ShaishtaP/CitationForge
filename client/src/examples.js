// Questions a first-time visitor can click, each shown only when its manual is in the list.
// The last one has no answer in the manuals: refusing is half of what this project shows.
// All three come from the development questions, never from the frozen test set.
const EXAMPLES = [
  { filename: 'nist_cybersecurity_framework_2.0.pdf', question: 'What are the four CSF Tiers?' },
  {
    filename: 'nasa_systems_engineering_handbook.pdf',
    question: 'What is the difference between product verification and product validation?',
  },
  {
    filename: 'nist_cybersecurity_framework_2.0.pdf',
    question: 'What cyber insurance coverage does the CSF recommend?',
    unanswerable: true,
  },
]

export function examplesFor(documents) {
  const ready = new Set(documents.filter((d) => d.status === 'ready').map((d) => d.filename))
  return EXAMPLES.filter((example) => ready.has(example.filename))
}
