import QtQuick

QtObject {
    property AvatarGeometry geometry: AvatarGeometry {}

    function rgba(c, a) { return Qt.rgba(c.r, c.g, c.b, Math.max(0, Math.min(1, a))) }
    function line(ctx, points, color, width, closed) {
        if (!points.length) return
        ctx.beginPath(); ctx.moveTo(points[0].x, points[0].y)
        for (var i = 1; i < points.length; i++) ctx.lineTo(points[i].x, points[i].y)
        if (closed) ctx.closePath()
        ctx.strokeStyle = color; ctx.lineWidth = width; ctx.stroke()
    }
    function path(ctx, points, fill, stroke, width) {
        ctx.beginPath(); ctx.moveTo(points[0].x, points[0].y)
        for (var i = 1; i < points.length; i++) ctx.lineTo(points[i].x, points[i].y)
        ctx.closePath(); ctx.fillStyle = fill; ctx.fill()
        if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = width || 1; ctx.stroke() }
    }
    function dot(ctx, x, y, r, color) {
        ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fillStyle = color; ctx.fill()
    }
    function facePoints(points, yaw, pitch, offset) {
        var out = []
        for (var i = 0; i < points.length; i++)
            out.push(geometry.point(points[i][0], points[i][1], yaw, pitch, offset || 0))
        return out
    }
    function halo(ctx, s) {
        var c = s.tone, p = s.phase
        var glow = ctx.createRadialGradient(180, 176, 28, 180, 176, 178)
        glow.addColorStop(0, rgba(c, 0.11)); glow.addColorStop(0.65, rgba(c, 0.035))
        glow.addColorStop(1, rgba(c, 0)); ctx.fillStyle = glow; ctx.fillRect(0, 0, 360, 440)
        ctx.strokeStyle = rgba(c, 0.12); ctx.lineWidth = 0.6
        ctx.beginPath(); ctx.arc(180, 177, 146, 0, Math.PI * 2); ctx.stroke()
        for (var j = 0; j < 80; j++) {
            var a = j * Math.PI / 40, r = j % 5 === 0 ? 153 : 149
            line(ctx, [{x: 180 + Math.cos(a) * r, y: 177 + Math.sin(a) * r},
                {x: 180 + Math.cos(a) * 146, y: 177 + Math.sin(a) * 146}],
                rgba(c, j % 5 === 0 ? 0.3 : 0.12), 0.7, false)
        }
        var spin = s.mode === "thinking" || s.mode === "executing" ? p * 0.6 : p * 0.09
        ctx.strokeStyle = rgba(c, 0.7); ctx.lineWidth = 1.6
        for (var k = 0; k < 3; k++) {
            var start = spin + k * 2.094
            ctx.beginPath(); ctx.arc(180, 177, 153, start, start + 0.20); ctx.stroke()
        }
        var corners = [[19, 48, 1, 1], [341, 48, -1, 1], [19, 333, 1, -1], [341, 333, -1, -1]]
        for (var n = 0; n < corners.length; n++) {
            var q = corners[n]
            line(ctx, [{x:q[0], y:q[1] + q[3]*13}, {x:q[0], y:q[1]},
                {x:q[0]+q[2]*13, y:q[1]}], rgba(c, 0.38), 1, false)
        }
    }
    function torso(ctx, s, yaw) {
        var c = s.tone, dx = Math.sin(yaw) * 8
        var neck = [{x:147+dx,y:278},{x:211+dx,y:278},{x:220,y:328},
            {x:250,y:346},{x:181,y:381},{x:112,y:346},{x:140,y:328}]
        var ng = ctx.createLinearGradient(130, 280, 220, 357)
        ng.addColorStop(0,"#142621"); ng.addColorStop(0.5,"#273b35"); ng.addColorStop(1,"#0a1513")
        path(ctx, neck, ng, rgba(c, 0.26), 1)
        for (var i = 0; i < 8; i++) {
            var y = 291+i*7
            line(ctx,[{x:147+dx-i*.7,y:y},{x:180+dx,y:y+8},{x:212+dx+i*.7,y:y}],rgba(c,0.20),0.7,false)
        }
        var chest = [{x:139,y:327},{x:117,y:341},{x:66,y:356},{x:25,y:388},
            {x:9,y:437},{x:351,y:437},{x:335,y:388},{x:294,y:356},{x:242,y:341},{x:221,y:327},
            {x:208,y:349},{x:180,y:363},{x:151,y:349}]
        var cg = ctx.createLinearGradient(180, 331, 180, 443)
        cg.addColorStop(0,"#19332c"); cg.addColorStop(.56,"#0f201c"); cg.addColorStop(1,"#08110f")
        path(ctx,chest,cg,rgba(c,.31),.9)
        for (var side = -1; side <= 1; side+=2) {
            var points = [{x:180+side*40,y:344},{x:180+side*78,y:358},
                {x:180+side*110,y:369},{x:180+side*145,y:397}]
            line(ctx,points,rgba(c,.52),1.1,false)
            for (var rib=0;rib<5;rib++) {
                var yy=373+rib*12
                line(ctx,[{x:180+side*30,y:yy+14},{x:180+side*77,y:yy},
                    {x:180+side*(121+rib*4),y:yy+5}],rgba(c,.15),.7,false)
            }
            line(ctx,[{x:180+side*125,y:371},{x:180+side*110,y:392},
                {x:180+side*118,y:425}],rgba(c,.35),1,false)
            dot(ctx,180+side*79,359,2.1,rgba(c,.7))
        }
        // The sternum light mirrors assistant state, not a hardware sensor.
        var coreGlow = ctx.createRadialGradient(180,386,1,180,386,31)
        coreGlow.addColorStop(0,rgba(c,.3)); coreGlow.addColorStop(1,rgba(c,0))
        ctx.fillStyle=coreGlow;ctx.fillRect(146,352,68,68)
        ctx.strokeStyle=rgba(c,.55);ctx.lineWidth=1
        ctx.beginPath();ctx.arc(180,386,16,0,Math.PI*2);ctx.stroke()
        ctx.beginPath();ctx.arc(180,386,11,0,Math.PI*2);ctx.stroke()
        var pulse=s.reduced?1:.8+.2*Math.sin(s.phase*2)
        path(ctx,[{x:180,y:377},{x:187,y:382},{x:185,y:391},{x:175,y:391},{x:173,y:382}],rgba(c,.55*pulse),null)
        line(ctx,[{x:180,y:403},{x:180,y:433}],rgba(c,.35),1,false)
    }
    function ears(ctx, s, yaw, pitch) {
        for (var side=-1;side<=1;side+=2) {
            var p=geometry.project({x:side*94,y:4,z:0},yaw,pitch)
            var ear=[{x:p.x-side*4,y:p.y-27},{x:p.x+side*6,y:p.y-23},
                {x:p.x+side*9,y:p.y+6},{x:p.x+side*1,y:p.y+32},{x:p.x-side*7,y:p.y+26}]
            path(ctx,ear,"#11231f",rgba(s.tone,.37),1)
            line(ctx,[{x:p.x+side*2,y:p.y-15},{x:p.x+side*3,y:p.y+7},
                {x:p.x-side*1,y:p.y+17}],rgba(s.tone,.6),1.2,false)
        }
    }
    function mesh(ctx, s, yaw, pitch) {
        var data=geometry.topology, points=[], c=s.tone
        for (var i=0;i<data.points.length;i++) points.push(geometry.project(data.points[i],yaw,pitch))
        for (var f=0;f<data.faces.length;f++) {
            var ids=data.faces[f]
            path(ctx,[points[ids[0]],points[ids[1]],points[ids[2]]],data.shades[f],null)
        }
        for (var r=0;r<data.rows;r++) {
            var ring=[]
            for (var col=0;col<data.columns;col++) ring.push(points[r*data.columns+col])
            line(ctx,ring,rgba(c,r%3===0?.23:.115),r%3===0?.65:.45,false)
        }
        for (var cc=0;cc<data.columns;cc++) {
            var meridian=[]
            for (var rr=0;rr<data.rows;rr++) meridian.push(points[rr*data.columns+cc])
            line(ctx,meridian,rgba(c,cc%3===0?.20:.09),.5,false)
        }
        for (var row=2;row<data.rows-1;row+=3)
            for (var column=2;column<data.columns-2;column+=3) {
                var node=points[row*data.columns+column]
                dot(ctx,node.x,node.y,.75,rgba(c,.52))
            }
        var silhouette=[]
        for(var left=0;left<data.rows;left++)silhouette.push(points[left*data.columns])
        for(var right=data.rows-1;right>=0;right--)silhouette.push(points[right*data.columns+data.columns-1])
        line(ctx,silhouette,rgba(c,.67),.9,true)
    }
    function details(ctx, s, yaw, pitch) {
        var c=s.tone
        line(ctx,facePoints([[-.73,-.65],[-.48,-.78],[0,-.84],[.48,-.78],[.73,-.65]],yaw,pitch,1),rgba(c,.56),1,false)
        line(ctx,facePoints([[0,-.84],[0,-.50],[0,-.38]],yaw,pitch,2),rgba(c,.42),.75,false)
        for(var side=-1;side<=1;side+=2) {
            var cheek=facePoints([[side*.84,.04],[side*.65,.14],[side*.51,.35],
                [side*.59,.51],[side*.77,.29]],yaw,pitch,2)
            path(ctx,cheek,rgba(c,.035),rgba(c,.32),.75)
            line(ctx,facePoints([[side*.08,-.13],[side*.11,.17],[side*.23,.29],
                [side*.15,.35],[side*.04,.33]],yaw,pitch,2),rgba(c,.57),.9,false)
            line(ctx,facePoints([[side*.67,.57],[side*.45,.79],[side*.22,.86]],yaw,pitch,1),rgba(c,.55),1,false)
            var temple=geometry.point(side*.89,-.25,yaw,pitch,1)
            dot(ctx,temple.x,temple.y,2.1,rgba(c,.8))
            dot(ctx,temple.x+side*3,temple.y+8,.9,rgba(c,.55))
        }
        var forehead=geometry.point(0,-.60,yaw,pitch,3)
        line(ctx,[{x:forehead.x-7,y:forehead.y-3},{x:forehead.x,y:forehead.y+2},
            {x:forehead.x+7,y:forehead.y-3}],"#e0c38e",1.2,false)
    }
    function eyes(ctx, s, yaw, pitch) {
        var c=s.tone, blink=1
        if(!s.reduced)blink=1-Math.exp(-Math.pow(((s.phase+1.1)%5.8-5.45)/.075,2))
        var openness=(s.mode==="offline"?.24:s.mode==="thinking"?.7:.9)*blink
        for(var side=-1;side<=1;side+=2) {
            var mid=side*.38, eye=[]
            for(var i=0;i<=20;i++) {
                var t=i*Math.PI/10
                eye.push(geometry.point(mid+Math.cos(t)*.235,-.15+Math.sin(t)*.063*openness,yaw,pitch,3))
            }
            path(ctx,eye,"#020c09",rgba(c,.7),1.1)
            var iris=geometry.point(mid+(s.mode==="thinking"?.014:0),-.15,yaw,pitch,5)
            ctx.save()
            ctx.beginPath();ctx.ellipse(iris.x-19,iris.y-8*openness,38,16*openness);ctx.clip()
            var glow=ctx.createRadialGradient(iris.x,iris.y,0,iris.x,iris.y,11)
            glow.addColorStop(0,"#edfff5");glow.addColorStop(.20,rgba(c,.95));glow.addColorStop(1,rgba(c,0))
            ctx.fillStyle=glow;ctx.fillRect(iris.x-12,iris.y-12,24,24)
            dot(ctx,iris.x,iris.y,4.8,rgba(c,.82))
            dot(ctx,iris.x,iris.y,2,"#071710")
            dot(ctx,iris.x-1.5,iris.y-1.6,1.1,"#f1fff7")
            ctx.restore()
            line(ctx,facePoints([[mid-side*.25,-.26],[mid,-.30],[mid+side*.24,-.26]],yaw,pitch,2),rgba(c,.60),1.5,false)
        }
    }
    function mouth(ctx, s, yaw, pitch) {
        var openness=s.mode==="speaking"?Math.min(.11,s.level*.14):.003
        var lip=facePoints([[-.29,.52],[-.14,.49],[0,.51],[.14,.49],[.29,.52],
            [.15,.54+openness],[0,.55+openness],[-.15,.54+openness]],yaw,pitch,3)
        path(ctx,lip,"#06120e",rgba(s.tone,.53),.85)
        line(ctx,facePoints([[-.24,.59+openness],[0,.62+openness],[.24,.59+openness]],yaw,pitch,2),rgba(s.tone,.4),.7,false)
    }
    function signals(ctx, s) {
        var c=s.tone
        for(var side=-1;side<=1;side+=2) {
            for(var i=0;i<17;i++) {
                var height=2+(s.mode==="listening"||s.mode==="speaking"?s.level:0)*20
                    *(0.25+.75*Math.abs(Math.sin(i*.87+s.phase*8)))
                ctx.fillStyle=rgba(c,.28+(i%3)*.11)
                ctx.fillRect(180+side*(134+i*2.8),195-height/2,1,height)
            }
        }
        if(s.ripple>0) {
            ctx.strokeStyle=rgba(c,s.ripple*.7);ctx.lineWidth=1.1
            ctx.beginPath();ctx.arc(180,176,105+(1-s.ripple)*66,0,Math.PI*2);ctx.stroke()
        }
        if(s.hand) {
            dot(ctx,326,326,3,rgba(c,.95))
            ctx.strokeStyle=rgba(c,.35);ctx.lineWidth=1
            ctx.beginPath();ctx.arc(326,326,7,0,Math.PI*2);ctx.stroke()
        }
        if(s.mode==="awaiting_confirmation") {
            ctx.strokeStyle=rgba(c,.70);ctx.lineWidth=2
            for(var j=0;j<12;j++) {
                ctx.beginPath();ctx.arc(180,177,158,j*Math.PI/6,j*Math.PI/6+.18);ctx.stroke()
            }
        }
    }
    function paint(ctx, width, height, s) {
        if(width<=0||height<=0)return
        var scale=Math.min(width/360,height/440)
        ctx.save();ctx.translate((width-360*scale)/2,(height-440*scale)/2);ctx.scale(scale,scale)
        ctx.lineJoin="round";ctx.lineCap="round"
        if(s.mode==="offline")ctx.globalAlpha=.48
        var yaw=-.10+(s.reduced?0:Math.sin(s.phase*.32)*.055)
        var pitch=s.mode==="thinking"?-.035:.012
        halo(ctx,s);torso(ctx,s,yaw);ears(ctx,s,yaw,pitch)
        mesh(ctx,s,yaw,pitch);details(ctx,s,yaw,pitch);eyes(ctx,s,yaw,pitch);mouth(ctx,s,yaw,pitch)
        signals(ctx,s)
        ctx.restore()
    }
}
