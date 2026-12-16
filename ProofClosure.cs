using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;
using System.Text.Json;

// Only the scalar IL fragment used by the fetch proof fixture. Read metadata without
// loading the target. A new operand kind or dispatch mechanism requires fresh review.
static class ProofClosure
{
    static readonly Dictionary<ushort, OpCode> Codes = typeof(OpCodes).GetFields()
        .Where(f => f.FieldType == typeof(OpCode))
        .Select(f => (OpCode)f.GetValue(null)!).ToDictionary(op => unchecked((ushort)op.Value));

    public static object Read(string file)
    {
        using var stream = File.OpenRead(file);
        using var pe = new PEReader(stream);
        var md = pe.GetMetadataReader();
        string Name(MethodDefinition def)
        {
            var type = md.GetTypeDefinition(def.GetDeclaringType());
            return md.GetString(type.Name) + "::" + md.GetString(def.Name);
        }

        var nodes = new SortedDictionary<string, object>();
        var seen = new Dictionary<string, MethodDefinitionHandle>();
        string Visit(MethodDefinitionHandle handle)
        {
            var def = md.GetMethodDefinition(handle);
            var name = Name(def);
            if (seen.TryGetValue(name, out var other))
            {
                if (other != handle || !nodes.ContainsKey(name)) throw new NotSupportedException(name);
                return name;
            }
            seen.Add(name, handle);
            var type = md.GetTypeDefinition(def.GetDeclaringType());
            if (!def.Attributes.HasFlag(MethodAttributes.Static) || def.RelativeVirtualAddress == 0 ||
                type.GetMethods().Any(h => md.GetString(md.GetMethodDefinition(h).Name) == ".cctor"))
                throw new NotSupportedException(name);
            var body = pe.GetMethodBody(def.RelativeVirtualAddress);
            if (body.ExceptionRegions.Length != 0) throw new NotSupportedException(name);
            var reader = body.GetILReader();
            var calls = new List<string>();
            while (reader.RemainingBytes > 0)
            {
                ushort code = reader.ReadByte();
                if (code == 0xfe) code = (ushort)(0xfe00 | reader.ReadByte());
                var op = Codes[code];
                if (op == OpCodes.Call)
                {
                    var target = MetadataTokens.EntityHandle(reader.ReadInt32());
                    if (target.Kind != HandleKind.MethodDefinition) throw new NotSupportedException(name);
                    calls.Add(Visit((MethodDefinitionHandle)target));
                    continue;
                }
                reader.Offset += op.OperandType switch
                {
                    OperandType.InlineNone => 0,
                    OperandType.ShortInlineI or OperandType.ShortInlineVar or OperandType.ShortInlineBrTarget => 1,
                    OperandType.InlineVar => 2,
                    OperandType.InlineI or OperandType.InlineBrTarget => 4,
                    OperandType.InlineI8 => 8,
                    _ => throw new NotSupportedException($"{name} uses {op}")
                };
            }
            var signature = md.GetBlobBytes(def.Signature);
            var locals = body.LocalSignature.IsNil ? Array.Empty<byte>() :
                md.GetBlobBytes(md.GetStandaloneSignature(body.LocalSignature).Signature);
            var content = JsonSerializer.SerializeToUtf8Bytes(new {
                name, def.Attributes, def.ImplAttributes, signature, locals, body.LocalVariablesInitialized,
                body.MaxStack, il = body.GetILBytes(), attributes = def.GetCustomAttributes().Select(a => {
                    var attr = md.GetCustomAttribute(a);
                    return new { constructor = MetadataTokens.GetToken(attr.Constructor), value = md.GetBlobBytes(attr.Value) };
                })
            });
            nodes.Add(name, new { hash = Convert.ToHexStringLower(SHA256.HashData(content)), calls });
            return name;
        }

        var roots = new SortedDictionary<string, string>();
        foreach (var h in md.MethodDefinitions)
        {
            var def = md.GetMethodDefinition(h);
            if (md.GetString(md.GetTypeDefinition(def.GetDeclaringType()).Name) is not ("Composition" or "Proof"))
                continue;
            foreach (var attr in def.GetCustomAttributes())
            {
                var ctor = md.GetCustomAttribute(attr).Constructor;
                if (ctor.Kind == HandleKind.MethodDefinition &&
                    Name(md.GetMethodDefinition((MethodDefinitionHandle)ctor)) == "ProveAttribute::.ctor")
                    roots.Add(md.GetString(def.Name), Visit(h));
            }
        }
        return new { roots, nodes };
    }
}
