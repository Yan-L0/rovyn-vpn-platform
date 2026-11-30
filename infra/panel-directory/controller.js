// Installed on the guarded UsersController of the pinned panel release.
Object.defineProperty(jt.prototype, 'rovynDirectory', {
  configurable: true,
  async value(request, body) {
    if (request.user?.role !== c3.ADMIN) throw new ct.ForbiddenException();
    if (typeof body?.search !== 'string' || body.search.length > 320) throw new ct.BadRequestException();
    const parsed = ic.RequestQuerySchema.safeParse(body.query);
    if (!parsed.success) throw new ct.BadRequestException();
    const search = body.search.trim().toLowerCase();
    const fs = require('node:fs/promises');
    let directory;
    try {
      const path = '/dev/shm/rovyn-owners.json';
      const stat = await fs.stat(path);
      if (Date.now() - stat.mtimeMs > 180000) throw new Error();
      directory = JSON.parse(await fs.readFile(path, 'utf8'));
    } catch {
      if (!search) return this.getUsers(parsed.data);
      throw new ct.ServiceUnavailableException('Owner directory unavailable');
    }
    const query = parsed.data;
    if (search) {
      const usernames = Object.values(directory).filter(row =>
        [row.name, row.access, ...row.telegram, ...row.email].some(
          field => field.toLowerCase().includes(search)
        )
      ).map(row => row.username);
      if (!usernames.length) return {response: {users: [], total: 0}};
      query.filters = [...(query.filters || []), {id: 'username', value: usernames}];
      query.filterModes = {...query.filterModes, username: 'equals'};
    }
    const result = await this.getUsers(query);
    for (const user of result.response.users) {
      const owner = directory[user.uuid];
      if (owner && owner.username === user.username) {
        user.rovynOwner = {name: owner.name, telegram: owner.telegram, email: owner.email, access: owner.access};
      }
    }
    return result;
  },
});
users_controller_ts_decorate([
  ct.Post('rovyn/directory'),
  roles_Roles(c3.ADMIN),
  ct.Header('Cache-Control', 'private, no-store'),
  ct.HttpCode(200),
  users_controller_ts_param(0, ct.Req()),
  users_controller_ts_param(1, ct.Body()),
], jt.prototype, 'rovynDirectory', null);
