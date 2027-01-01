// Species descriptions put bud and twig notes in "other". Pair comparisons have explicit tags.
const leaves = { leaf: ['shape', 'edge', 'stalk', 'detail'], fallen: ['edge', 'shape', 'detail', 'stalk'] };
const notes = { bud: /\b(buds?|gemm[ae])\b/i, twig: /\b(twigs?|shoots?|ramett[oi]|gett[oi]|germogl(?:io|i))\b/i };

// Promote the chosen clues without losing the author's order for the rest.
export function orderClues(parts, sight, other = '') {
  const visible = (leaves[sight] ?? [sight]).filter(p => parts.includes(p));
  const check = sight === 'fallen' ? ['bud', 'twig', 'bark'].filter(p => parts.includes(p)) : [];
  if (parts.includes('other')) {
    if (notes[sight]?.test(other)) visible.push('other');
    if (sight === 'fallen' && (notes.bud.test(other) || notes.twig.test(other))) check.unshift('other');
  }
  const first = [...visible, ...check];
  return { visible, check: check[0], ordered: [...first, ...parts.filter(p => !first.includes(p))] };
}

function species(node) {
  return node.species ?? node.choices.flatMap(c => species(c.next));
}

// Replay answers so any earlier step can be changed. A skipped fork leaves both
// branches live. Each later answer can only narrow the branch being asked about.
export function keyProgress(key, answers) {
  const branches = [key], trail = [];
  for (const answer of answers) {
    const index = branches.findIndex(node => node.choices);
    const { choices } = branches[index];
    trail.push(answer === null ? { part: choices[0].part, text: null } : choices[answer]);
    const keep = answer === null ? choices : [choices[answer]];
    branches.splice(index, 1, ...keep.map(c => c.next));
  }
  const question = branches.find(node => node.choices);
  // A variable species can occur at several ends of the same key.
  const names = [...new Set(branches.flatMap(species))];
  const scope = question && branches.length > 1 ? [...new Set(species(question))] : [];
  return { trail, question, names, scope };
}
