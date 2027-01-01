// Who may log in, and which rows they get. In database terms: pg_hba + roles, then row-level security.
const LOGINS = {
  acme_reader: { password: process.env.ACME_SQL_PASSWORD, companyId: 1 },
  globex_reader: { password: process.env.GLOBEX_SQL_PASSWORD, companyId: 2 },
  // A valid login with no company. It must get an error, never all rows.
  nocompany_reader: { password: process.env.NOCOMPANY_SQL_PASSWORD },
};

// Every cube a query touches. Members are "cube.member" strings, or objects when the SQL API
// pushes an expression down (cubeName = main cube, cubeParams = every cube the expression uses).
function cubesIn(node, found = new Set()) {
  if (typeof node === 'string') found.add(node.split('.')[0]);
  else if (Array.isArray(node)) node.forEach((n) => cubesIn(n, found));
  else if (node && typeof node === 'object') {
    if (node.cubeName) found.add(node.cubeName);
    (node.expression?.cubeParams || node.cubeParams || []).forEach((c) => found.add(c));
    const member = node.member || node.dimension;
    if (member) cubesIn(member, found);
    cubesIn(node.and || [], found);
    cubesIn(node.or || [], found);
  }
  return found;
}

module.exports = {
  // Runs for each new SQL connection. Cube compares the returned password with the client's.
  checkSqlAuth: (req, user) => {
    const login = Object.hasOwn(LOGINS, user || '') ? LOGINS[user] : undefined;
    if (!login || !login.password) throw new Error('Access denied');
    return { password: login.password, securityContext: { companyId: login.companyId } };
  },

  // Runs for each query, on every API. Adds "company_id = mine" for every cube used.
  queryRewrite: (query, { securityContext }) => {
    const companyId = securityContext?.companyId;
    if (!Number.isInteger(companyId)) throw new Error('No company on this login: query refused');
    const cubes = cubesIn([
      ...(query.measures || []), ...(query.dimensions || []), ...(query.segments || []),
      ...(query.timeDimensions || []), ...(query.filters || []),
    ]);
    if (cubes.size === 0) throw new Error('Cannot tell which cubes this query uses: query refused');
    return {
      ...query,
      filters: [
        ...(query.filters || []),
        ...[...cubes].map((c) => ({ member: `${c}.company_id`, operator: 'equals', values: [String(companyId)] })),
      ],
    };
  },
};
