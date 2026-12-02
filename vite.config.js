// BACKEND_PORT lets a second frontend instance proxy to a second backend (e.g. a live one next to an offline one).
const port = process.env.BACKEND_PORT || '5001';
export default { server: { proxy: { '/api': `http://127.0.0.1:${port}` } } };
